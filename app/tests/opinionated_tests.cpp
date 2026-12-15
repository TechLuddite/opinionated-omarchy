#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickItem>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QRegularExpression>
#include <QSqlDatabase>
#include <QSqlQuery>
#include <QTemporaryDir>
#include <QtTest>

#include "backend.h"
#include "theme.h"
#include "translator.h"

namespace {

bool write(const QString &path, const QByteArray &contents) {
    QFile file(path);
    return file.open(QIODevice::WriteOnly) && file.write(contents) == contents.size();
}

int lines(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll().count('\n') : 0;
}

// The window's item with this objectName. What a Repeater, ListView or Loader
// makes isn't a QObject child of the window, so findChild never finds it; walk
// the items instead. Popups aren't items: find those with findChild.
QQuickItem *item(QQuickItem *from, const QString &name) {
    for (auto *child : from->childItems()) {
        if (child->objectName() == name)
            return child;
        if (auto *found = item(child, name))
            return found;
    }
    return nullptr;
}

// A hyprctl that answers with response.json beside it and counts its calls.
QString fakeHyprctl(const QString &directory) {
    const QString command = directory + "/hyprctl";
    write(command, "#!/bin/bash\necho >> '" + directory.toUtf8() + "/calls'\ncat '" + directory.toUtf8()
                       + "/response.json'\n");
    QFile::setPermissions(command, QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
    return command;
}

QJsonObject readCatalog(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(file.readAll()).object() : QJsonObject();
}

// The placeholders in a text, sorted: %1 to %99, and the count (%n, %Ln).
QStringList placeholders(const QString &text) {
    static const QRegularExpression placeholder("%L?(?:[1-9][0-9]?|n)");
    QStringList found;
    for (auto it = placeholder.globalMatch(text); it.hasNext();)
        found << it.next().captured();
    found.sort();
    return found;
}

// Every text the sources hand to qsTr() or tr(), and whether a call passes it
// a count. It walks the code a token at a time, so a string never hides a
// comment or the other way round, C++'s adjacent literals join, and QML's
// single quotes count. A text that isn't a literal can't be in a catalog.
QMap<QString, bool> translatables(const QString &folder, QStringList *problems) {
    QMap<QString, bool> found;
    for (const QFileInfo &info : QDir(folder).entryInfoList({"*.qml", "*.js", "*.cpp", "*.h"}, QDir::Files)) {
        QFile file(info.filePath());
        if (!file.open(QIODevice::ReadOnly))
            continue;
        const QString code = QString::fromUtf8(file.readAll());
        qsizetype i = 0;
        auto literal = [&](QString *text) {
            const QChar quote = code[i++];
            for (; i < code.size() && code[i] != quote; ++i) {
                if (code[i] == '\\' && i + 1 < code.size()) {
                    const QChar escaped = code[++i];
                    const int digits = escaped == 'u' ? 4 : escaped == 'x' ? 2 : 0;
                    bool hex = false;
                    const ushort unit = code.mid(i + 1, digits).toUShort(&hex, 16);
                    if (digits && hex) {
                        *text += QChar(unit);
                        i += digits;
                    } else {
                        *text += escaped == 'n' ? QChar('\n') : escaped == 't' ? QChar('\t') : escaped;
                    }
                } else {
                    *text += code[i];
                }
            }
            ++i;
        };
        auto skipSpace = [&] {
            while (i < code.size() && code[i].isSpace())
                ++i;
        };
        while (i < code.size()) {
            const QChar c = code[i];
            if (code.mid(i, 2) == "//") {
                i = code.indexOf('\n', i);
                if (i < 0)
                    break;
            } else if (code.mid(i, 2) == "/*") {
                i = code.indexOf("*/", i + 2);
                if (i < 0)
                    break;
                i += 2;
            } else if (c == '"' || c == '\'') {
                QString skipped;
                literal(&skipped);
            } else if (c.isLetter() || c == '_') {
                const qsizetype start = i;
                while (i < code.size() && (code[i].isLetterOrNumber() || code[i] == '_'))
                    ++i;
                const QString word = code.mid(start, i - start);
                skipSpace();
                if ((word != "qsTr" && word != "tr") || i >= code.size() || code[i] != '(')
                    continue;
                ++i;
                skipSpace();
                if (i >= code.size() || (code[i] != '"' && code[i] != '\'')) {
                    *problems << info.fileName() + ": not a literal: " + code.mid(start, 40);
                    continue;
                }
                QString text;
                do {
                    literal(&text);
                    skipSpace();
                } while (i < code.size() && code[i] == '"');
                // The arguments after the text, to the call's closing parenthesis.
                int depth = 0, commas = 0;
                while (i < code.size()) {
                    const QChar d = code[i];
                    if (d == '"' || d == '\'') {
                        QString skipped;
                        literal(&skipped);
                        continue;
                    }
                    if (d == '(' || d == '[' || d == '{')
                        ++depth;
                    else if ((d == ')' || d == ']' || d == '}') && depth-- == 0)
                        break;
                    else if (d == ',' && depth == 0)
                        ++commas;
                    ++i;
                }
                found[text] = found.value(text) || commas >= 2;
            } else {
                ++i;
            }
        }
    }
    return found;
}

} // namespace

class OpinionatedTests : public QObject {
    Q_OBJECT

private slots:
    void initTestCase() { QQuickStyle::setStyle("Material"); }

    void createSyntheticUpstreamDb(const QString &dbPath, const QString &packId, const QString &packName,
                                   const QString &slug, const QString &title) {
        const QString cname = "test_seed_" + packId + "_" + QString::number(QRandomGenerator::global()->generate());
        {
            QSqlDatabase db = QSqlDatabase::addDatabase("QSQLITE", cname);
            db.setDatabaseName(dbPath);
            QVERIFY(db.open());
            QSqlQuery q(db);
            QVERIFY(q.exec("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"));
            QVERIFY(q.exec("CREATE TABLE categories (key TEXT PRIMARY KEY, label TEXT NOT NULL)"));
            QVERIFY(q.exec("CREATE TABLE problems ("
                           "id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT, category TEXT, "
                           "symptom TEXT NOT NULL, cause TEXT, fix TEXT NOT NULL, verify TEXT, "
                           "severity TEXT, frequency TEXT, danger TEXT, audit_status TEXT, "
                           "audit_confidence TEXT, audit_note TEXT, cause_reconciled TEXT, checked_against TEXT)"));
            QVERIFY(q.exec("CREATE TABLE problem_tags (problem_id INTEGER, tag TEXT, PRIMARY KEY (problem_id, tag))"));
            QVERIFY(q.exec("CREATE TABLE problem_sources (problem_id INTEGER, url TEXT)"));
            QVERIFY(q.exec("CREATE VIRTUAL TABLE problems_fts USING fts5(title, symptom, cause, fix, tags, problem_id UNINDEXED)"));
            QVERIFY(q.exec("CREATE TABLE skills (name TEXT PRIMARY KEY, description TEXT, files_json TEXT)"));
            QVERIFY(q.exec("CREATE TABLE skill_docs (skill_name TEXT, filename TEXT, body TEXT, PRIMARY KEY (skill_name, filename))"));
            QVERIFY(q.exec("CREATE TABLE assets (name TEXT PRIMARY KEY, skill_name TEXT, filename TEXT, mode INTEGER, sha256 TEXT, size INTEGER, content BLOB)"));

            q.prepare("INSERT INTO meta VALUES (?, ?)");
            for (const auto &kv : QList<QPair<QString, QString>>{
                     {"pack_id", packId}, {"pack_name", packName}, {"omarchy_version", "4.6.0-1"},
                     {"git_commit", "1234567890abcdef1234567890abcdef12345678"}, {"built_at", "2026-12-15T00:00:00Z"},
                     {"corpus_count", "1"}, {"skill_count", "1"}, {"doc_count", "1"}, {"asset_count", "0"}}) {
                q.addBindValue(kv.first);
                q.addBindValue(kv.second);
                QVERIFY(q.exec());
            }
            QVERIFY(q.exec("INSERT INTO categories VALUES ('boot-kernel', 'Boot & Kernel')"));
            q.prepare("INSERT INTO problems VALUES (1, ?, ?, 'boot-kernel', 'Kernel panic on boot', 'Missing hook', 'Add zz-custom.conf', 'mkinitcpio -g /tmp/test.img', 'high', 'common', 'Can break boot', 'corrected', 'high', 'Verified on 4.6', '2026-12-15', '4.6.0-1 2026-12-15')");
            q.addBindValue(slug);
            q.addBindValue(title);
            QVERIFY(q.exec());
            q.prepare("INSERT INTO problems_fts VALUES (?, 'Kernel panic on boot', 'Missing hook', 'Add zz-custom.conf', 'boot kernel', 1)");
            q.addBindValue(title);
            QVERIFY(q.exec());
            QVERIFY(q.exec("INSERT INTO problem_tags VALUES (1, 'boot')"));
            QVERIFY(q.exec("INSERT INTO skills VALUES ('omarchy', 'Core Omarchy skill', '[\"SKILL.md\"]')"));
            QVERIFY(q.exec("INSERT INTO skill_docs VALUES ('omarchy', 'SKILL.md', '# Omarchy Guide')"));
            db.close();
        }
        QSqlDatabase::removeDatabase(cname);
    }

    void backendMultiPackDualDbCrudAndLinks() {
        QTemporaryDir dir;
        const QString regPath = dir.path() + "/registry.db";
        const QString up1 = dir.path() + "/up1.db";
        const QString loc1 = dir.path() + "/loc1/local.db";
        const QString up2 = dir.path() + "/up2.db";
        const QString loc2 = dir.path() + "/loc2/local.db";

        createSyntheticUpstreamDb(up1, "omarchy", "Omarchy", "mkinitcpio-lvm-hook", "LVM hook ordering");
        createSyntheticUpstreamDb(up2, "scout", "Luddite Scout", "scout-s7-sudo", "Plugin sudo check");

        Backend backend(regPath);
        QVERIFY(backend.addPack("omarchy", "Omarchy", "Core OS pack", up1, loc1, "", "", "TechLuddite/opinionated-omarchy"));
        QVERIFY(backend.addPack("scout", "Luddite Scout", "Security pack", up2, loc2, "", "", "TechLuddite/Luddite-Scout"));
        QVERIFY(backend.packs().size() >= 2);

        backend.selectPack("omarchy");
        QCOMPARE(backend.activePackId(), QString("omarchy"));
        QCOMPARE(backend.upstreamItems().size(), 1);
        QCOMPARE(backend.selectedUpstream().value("slug").toString(), QString("mkinitcpio-lvm-hook"));

        // Draft a linked override from upstream and save to SQLite local.db.
        const QVariantMap draft = backend.draftFromUpstream("corpus:mkinitcpio-lvm-hook", "override");
        QCOMPARE(draft.value("kind").toString(), QString("override"));
        QCOMPARE(draft.value("sourceSlug").toString(), QString("mkinitcpio-lvm-hook"));
        QCOMPARE(draft.value("relation").toString(), QString("override"));

        const QString savedId = backend.saveLocalEntry(
            draft.value("id").toString(), draft.value("kind").toString(), draft.value("title").toString(),
            draft.value("summary").toString(), draft.value("body").toString() + "Keep custom hook.",
            draft.value("tags").toString(), draft.value("supersedes").toString(),
            draft.value("sourceSlug").toString(), draft.value("relation").toString());
        QVERIFY(!savedId.isEmpty());
        QCOMPARE(backend.localItems().size(), 1);
        QCOMPARE(backend.selectedUpstream().value("linkedLocal").toList().size(), 1);

        // Archive, restore, verify hash, switch packs, and delete cleanly.
        QVERIFY(backend.setLocalActive(savedId, false));
        QCOMPARE(backend.localItems().size(), 0);
        backend.setLocalKindFilter("archived");
        QCOMPARE(backend.localItems().size(), 1);
        QVERIFY(backend.setLocalActive(savedId, true));
        backend.setLocalKindFilter("all");
        QCOMPARE(backend.localItems().size(), 1);

        backend.runVerifyHash();
        QCOMPARE(backend.packStatus().value("upstreamSha256").toString().size(), 64);
        QVERIFY(backend.packStatus().value("upstreamIntegrityOk").toBool());

        backend.selectPack("scout");
        QCOMPARE(backend.activePackId(), QString("scout"));
        QCOMPARE(backend.selectedUpstream().value("slug").toString(), QString("scout-s7-sudo"));
        QCOMPARE(backend.localItems().size(), 0);

        backend.selectPack("omarchy");
        QVERIFY(backend.deleteLocalEntry(savedId));
        QCOMPARE(backend.localItems().size(), 0);
    }

    void themeFallsBack() {
        QTemporaryDir dir;
        Theme theme(dir.path());
        QCOMPARE(theme.accent(), QColor("#FFD60A"));
        QCOMPARE(theme.accentForeground(), QColor("black"));
        QVERIFY(!theme.light());
        QCOMPARE(theme.radius(), 0);
    }

    void themeReadsThePalette() {
        QTemporaryDir dir;
        QVERIFY(QDir(dir.path()).mkpath("theme"));
        QVERIFY(write(dir.path() + "/theme/colors.toml", "mode = \"light\"\n"
                                                         "theme_type = \"dark\"\n"
                                                         "accent = \"#112233\"\n"
                                                         "bg = #fafafa # paper\n"
                                                         "foreground = '#202020'\n"
                                                         "color1 = \"#aa0000\"\n"));

        Theme theme(dir.path());
        QCOMPARE(theme.accent(), QColor("#112233"));
        QCOMPARE(theme.accentForeground(), QColor("white"));
        QCOMPARE(theme.background(), QColor("#fafafa"));
        QCOMPARE(theme.foreground(), QColor("#202020"));
        QCOMPARE(theme.colors().value("red").value<QColor>(), QColor("#aa0000"));
        QVERIFY(theme.light());
    }

    void themeAsksHyprlandAgainOnlyWhenItReloads() {
        // The fake Hyprland lives outside the theme directory, whose changes
        // the Theme also follows.
        QTemporaryDir dir, hypr;
        const QString command = fakeHyprctl(hypr.path());
        QVERIFY(write(hypr.filePath("response.json"), "{\"int\":4}"));
        QLocalServer events;
        QVERIFY(events.listen(hypr.filePath("events.sock")));

        // Once on start, and once more when the event socket connects.
        Theme theme(dir.path(), nullptr, command, events.fullServerName());
        QTRY_VERIFY(events.hasPendingConnections());
        QLocalSocket *hyprland = events.nextPendingConnection();
        QTRY_COMPARE(lines(hypr.filePath("calls")), 2);
        QTRY_COMPARE(theme.radius(), 4);

        QVERIFY(write(hypr.filePath("response.json"), "{\"int\":10}"));
        QTest::qWait(300);
        QCOMPARE(lines(hypr.filePath("calls")), 2);
        // Events arrive in pieces; only a whole configreloaded line counts.
        hyprland->write("activewindow>>kitty,~\nconfigrel");
        hyprland->flush();
        QTest::qWait(100);
        QCOMPARE(lines(hypr.filePath("calls")), 2);
        hyprland->write("oaded>>\n");
        QTRY_COMPARE(theme.radius(), 10);
        QCOMPARE(lines(hypr.filePath("calls")), 3);
    }

    void themeReachesHyprlandOnceItListens() {
        QTemporaryDir dir, hypr;
        const QString command = fakeHyprctl(hypr.path());
        QVERIFY(write(hypr.filePath("response.json"), "{\"int\":4}"));
        Theme theme(dir.path(), nullptr, command, hypr.filePath("events.sock"));
        QTRY_COMPARE(theme.radius(), 4);

        QVERIFY(write(hypr.filePath("response.json"), "{\"int\":8}"));
        QLocalServer events;
        QVERIFY(events.listen(hypr.filePath("events.sock")));
        QTRY_VERIFY_WITH_TIMEOUT(events.hasPendingConnections(), 5000);
        QTRY_COMPARE(theme.radius(), 8);
    }

    void translatorFallsBackToEnglish() {
        QTemporaryDir dir;
        Translator translator(dir.path() + "/language", dir.path());
        QCOMPARE(translator.language(), QString("en"));
        QVERIFY(translator.translate("Main", "Save").isNull());
    }

    void translatorFollowsTheLanguageFile() {
        QTemporaryDir dir;
        QVERIFY(write(dir.path() + "/language", "pt-BR\n"));
        QVERIFY(write(dir.path() + "/pt.json", R"({"Save": "Guardar", "Open": "Abrir"})"));
        QVERIFY(write(dir.path() + "/pt-BR.json", R"({"Save": "Salvar"})"));

        Translator translator(dir.path() + "/language", dir.path());
        QCOMPARE(translator.language(), QString("pt-BR"));
        QCOMPARE(translator.translate("Main", "Save"), QString("Salvar"));
        QCOMPARE(translator.translate("Main", "Open"), QString("Abrir"));
        QVERIFY(translator.translate("Main", "Quit").isNull());
    }

    void translatorSeesAFirstPick() {
        // Before the first pick there is no ~/.config/omarchy to watch.
        QTemporaryDir dir;
        QVERIFY(write(dir.path() + "/da.json", R"({"Save": "Gem"})"));
        Translator translator(dir.path() + "/omarchy/language", dir.path());
        QVERIFY(QDir(dir.path()).mkpath("omarchy"));
        QVERIFY(write(dir.path() + "/omarchy/language", "da\n"));
        QTRY_COMPARE(translator.translate("Main", "Save"), QString("Gem"));
    }

    void translatorPicksPluralForms() {
        QTemporaryDir dir;
        QVERIFY(write(dir.path() + "/language", "ru\n"));
        QVERIFY(write(dir.path() + "/en.json", R"({"%n clips": {"one": "%n clip", "other": "%n clips"},
                                                   "%n files": {"one": "%n file", "other": "%n files"}})"));
        QVERIFY(write(dir.path() + "/ru.json", R"({"%n clips": {"one": "%n клип", "few": "%n клипа", "many": "%n клипов", "other": "%n клипа"}})"));

        Translator translator(dir.path() + "/language", dir.path());
        QCOMPARE(translator.translate("Main", "%n clips", nullptr, 21), QString("%n клип"));
        QCOMPARE(translator.translate("Main", "%n clips", nullptr, 22), QString("%n клипа"));
        QCOMPARE(translator.translate("Main", "%n clips", nullptr, 25), QString("%n клипов"));
        // An untranslated counted string falls back to English, with English rules.
        QCOMPARE(translator.translate("Main", "%n files", nullptr, 21), QString("%n files"));
    }

    void englishCatalogListsEveryString() {
        // en.json is what translators work from: every text the sources
        // translate is in it, as itself or, when counted, as its English
        // plural forms, and nothing else is.
        const QString sources = QFileInfo(QFINDTESTDATA("../src/Main.qml")).absolutePath();
        QStringList problems;
        const QMap<QString, bool> used = translatables(sources, &problems);
        const QJsonObject english = readCatalog(sources + "/i18n/en.json");
        for (auto it = used.begin(); it != used.end(); ++it) {
            const QJsonValue value = english.value(it.key());
            if (value.isUndefined())
                problems << "missing from en.json: " + it.key();
            else if (it.value() && (value.toObject().keys() != QStringList{"one", "other"}
                                    || value.toObject().value("other").toString() != it.key()))
                problems << "counted, so needs its one and other forms: " + it.key();
            else if (!it.value() && value.toString() != it.key())
                problems << "should be itself: " + it.key();
        }
        for (const QString &key : english.keys())
            if (!used.contains(key))
                problems << "in en.json but no source translates it: " + key;
        QVERIFY2(problems.isEmpty(), qPrintable(problems.join('\n')));
    }

    void catalogsMatchTheEnglishOne() {
        // A catalog may lack a string (it shows in English meanwhile), but what
        // it has translates something in en.json, with the same placeholders,
        // and a counted string has every form its language uses.
        const QString folder = QFileInfo(QFINDTESTDATA("../src/i18n/en.json")).absolutePath();
        const QJsonObject english = readCatalog(folder + "/en.json");
        QStringList problems;
        for (const QFileInfo &file : QDir(folder).entryInfoList({"*.json"}, QDir::Files)) {
            const QString code = file.completeBaseName();
            const QJsonObject catalog = readCatalog(file.filePath());
            if (catalog.isEmpty())
                problems << code + ": not a JSON object, or empty";
            // Some languages reach a form only at a million ("many" in French).
            QSet<QString> categories{"other", Translator::pluralCategory(code, 1000000)};
            for (long long n = 0; n <= 1000; ++n)
                categories << Translator::pluralCategory(code, n);
            for (auto it = catalog.begin(); it != catalog.end(); ++it) {
                const QString where = code + ": " + it.key() + ": ";
                const QJsonValue source = english.value(it.key());
                if (source.isUndefined()) {
                    problems << where + "not in en.json";
                } else if (source.isString()) {
                    if (!it.value().isString() || it.value().toString().isEmpty())
                        problems << where + "needs a translation";
                    else if (placeholders(it.value().toString()) != placeholders(it.key()))
                        problems << where + "has other placeholders than the English";
                } else {
                    const QJsonObject forms = it.value().toObject();
                    const QStringList wanted = placeholders(source.toObject().value("other").toString());
                    for (const QString &category : categories)
                        if (forms.value(category).toString().isEmpty())
                            problems << where + "needs its " + category + " form";
                    // A form other than "other" may say its number in words.
                    for (auto form = forms.begin(); form != forms.end(); ++form) {
                        const QStringList has = placeholders(form.value().toString());
                        QStringList needed = wanted;
                        if (form.key() != "other")
                            needed.removeIf([&](const QString &p) { return p.endsWith('n') && !has.contains(p); });
                        if (has != needed)
                            problems << where + form.key() + " has other placeholders than the English";
                    }
                }
            }
        }
        QVERIFY2(problems.isEmpty(), qPrintable(problems.join('\n')));
    }

    void windowLoadsAndAnswersTheKeyboard() {
        QTemporaryDir dir;
        const QString regPath = dir.path() + "/registry.db";
        const QString upDb = dir.path() + "/up.db";
        const QString locDb = dir.path() + "/loc/local.db";
        createSyntheticUpstreamDb(upDb, "omarchy", "Omarchy", "mkinitcpio-lvm-hook", "LVM hook ordering");

        Translator translator(dir.path() + "/language");
        QCoreApplication::installTranslator(&translator);
        Theme theme(dir.path());
        Backend backend(regPath);
        QVERIFY(backend.addPack("omarchy", "Omarchy", "Test pack", upDb, locDb, "", "", ""));
        backend.selectPack("omarchy");

        QQmlApplicationEngine engine;
        QStringList warnings;
        connect(&engine, &QQmlEngine::warnings, this, [&](const QList<QQmlError> &errors) {
            for (const auto &error : errors)
                warnings << error.toString();
        });
        engine.rootContext()->setContextProperty("translator", &translator);
        engine.rootContext()->setContextProperty("theme", &theme);
        engine.rootContext()->setContextProperty("backend", &backend);
        engine.rootContext()->setContextProperty("initialTab", QString());
        engine.load(QUrl("qrc:/Main.qml"));
        QVERIFY(!engine.rootObjects().isEmpty());
        auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
        QVERIFY(window);
        QVERIFY(QTest::qWaitForWindowExposed(window));
        window->requestActivate();
        QVERIFY(QTest::qWaitForWindowActive(window));

        // Upstream detail loads cleanly from SQLite.
        auto *detailTitle = item(window->contentItem(), "upstreamDetailTitle");
        QVERIFY(detailTitle);
        QCOMPARE(detailTitle->property("text").toString(), QString("LVM hook ordering"));

        // Highlighted tab button caption uses theme.accentForeground.
        auto *tabUp = item(window->contentItem(), "tabUpstream");
        QVERIFY(tabUp);
        QCOMPARE(tabUp->property("contentItem").value<QQuickItem *>()->property("color").value<QColor>(),
                 theme.accentForeground());

        // Keyboard shortcuts switch tabs and open/close help popup cleanly.
        QTest::keyClick(window, '2');
        QCOMPARE(window->property("mode").toInt(), 1);
        QTest::keyClick(window, '3');
        QCOMPARE(window->property("mode").toInt(), 2);
        QTest::keyClick(window, '1');
        QCOMPARE(window->property("mode").toInt(), 0);

        // Starting a draft from Upstream shows Cancel, and Cancel returns cleanly to Upstream.
        QMetaObject::invokeMethod(window, "startFromUpstream", Q_ARG(QVariant, QString("note")));
        QCOMPARE(window->property("mode").toInt(), 1);
        QVERIFY(window->property("localEditingNew").toBool());
        auto *cancelBtn = item(window->contentItem(), "cancelLocalBtn");
        QVERIFY(cancelBtn);
        QVERIFY(cancelBtn->isVisible());
        QMetaObject::invokeMethod(window, "cancelLocalEdit");
        QVERIFY(!window->property("localEditingNew").toBool());
        QCOMPARE(window->property("mode").toInt(), 0);

        // Change-driving Maintenance actions ask for confirmation first, and Escape dismisses safely.
        auto *maintConfirm = window->findChild<QObject *>("maintConfirmDialog");
        QVERIFY(maintConfirm);
        QMetaObject::invokeMethod(window, "askMaintConfirm",
                                  Q_ARG(QVariant, QString("rebuild")),
                                  Q_ARG(QVariant, QString("Rebuild?")),
                                  Q_ARG(QVariant, QString("Confirm test")),
                                  Q_ARG(QVariant, QString("")));
        QTRY_VERIFY(maintConfirm->property("opened").toBool());
        QVERIFY(!backend.busy());
        QMetaObject::invokeMethod(maintConfirm, "reject");
        QTRY_VERIFY(!maintConfirm->property("visible").toBool());
        QVERIFY(!backend.busy());

        auto *help = window->findChild<QObject *>("helpPopup");
        QVERIFY(help);
        QTest::keyClick(window, '?');
        QTRY_VERIFY(help->property("opened").toBool());
        QTest::keyClick(window, Qt::Key_Escape);
        QTRY_VERIFY(!help->property("visible").toBool());

        QVERIFY2(warnings.isEmpty(), qPrintable(warnings.join('\n')));
        QCoreApplication::removeTranslator(&translator);
    }

    void themeReadsShellFontConfig() {
        QTemporaryDir dir;
        QVERIFY(QDir().mkpath(dir.path() + "/theme"));
        QVERIFY(write(dir.path() + "/theme/colors.toml", "background = \"#0b0c16\"\nforeground = \"#ddf7ff\"\naccent = \"#82fb9c\"\n"));
        QVERIFY(write(dir.path() + "/theme/shell.toml",
                      "[bar]\nsize-horizontal = 26\n\n[font]\nbase-size = 14 # scaled\nfamily = \"JetBrainsMono Nerd Font\"\n"));

        Theme theme(dir.path());
        QCOMPARE(theme.fontFamily(), QString("JetBrainsMono Nerd Font"));
        QVERIFY(qAbs(theme.textScale() - (14.0 / 12.0)) < 0.001);
    }
};

QTEST_MAIN(OpinionatedTests)
#include "opinionated_tests.moc"
