#include "backend.h"

#include <QClipboard>
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QSet>
#include <QSqlDatabase>
#include <QSqlError>
#include <QSqlQuery>
#include <QStandardPaths>
#include <atomic>

namespace {

std::atomic<int> g_connSeq{1};

QString defaultRegistryPath() {
    if (const QString env = qEnvironmentVariable("OPINIONATED_REGISTRY_DB"); !env.isEmpty())
        return env;
    const QString xdg = qEnvironmentVariable("XDG_DATA_HOME");
    const QString base = xdg.isEmpty() ? (QDir::homePath() + "/.local/share") : xdg;
    return base + "/opinionated/registry.db";
}

QString firstNonEmptyLine(const QString &text, int limit = 120) {
    for (const QString &raw : text.split('\n')) {
        QString line = raw.trimmed();
        while (line.startsWith('#'))
            line.remove(0, 1);
        line = line.trimmed();
        if (!line.isEmpty())
            return line.size() > limit ? (line.left(limit - 3) + "...") : line;
    }
    return {};
}

QString normalizeTags(const QString &raw) {
    static const QRegularExpression sep(QStringLiteral("[\\s,]+"));
    QStringList out;
    QSet<QString> seen;
    for (const QString &part : raw.split(sep, Qt::SkipEmptyParts)) {
        const QString clean = part.trimmed().toLower();
        if (!clean.isEmpty() && !seen.contains(clean)) {
            seen.insert(clean);
            out << clean;
        }
    }
    return out.join(' ');
}

QStringList queryTokens(const QString &raw) {
    static const QRegularExpression tokRe(QStringLiteral("[A-Za-z0-9_./-]+"));
    static const QSet<QString> stop = {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
        "in", "is", "it", "of", "on", "or", "the", "this", "to", "with",
    };
    QStringList all;
    QStringList filtered;
    for (auto it = tokRe.globalMatch(raw); it.hasNext();) {
        const QString tok = it.next().captured();
        if (tok.size() > 1) {
            all << tok;
            if (!stop.contains(tok.toLower()))
                filtered << tok;
        }
    }
    return filtered.isEmpty() ? all : filtered;
}

}  // namespace

Backend::Backend(const QString &registryPath, QObject *parent)
    : QObject(parent),
      m_registryPath(registryPath.isEmpty() ? defaultRegistryPath() : registryPath) {
    const int seq = g_connSeq.fetch_add(1);
    m_regConnName = QStringLiteral("opinionated_reg_%1").arg(seq);
    m_upConnName = QStringLiteral("opinionated_up_%1").arg(seq);
    m_locConnName = QStringLiteral("opinionated_loc_%1").arg(seq);

    connect(&m_proc, &QProcess::readyReadStandardOutput, this, [this] {
        const QByteArray chunk = m_proc.readAllStandardOutput();
        m_procStdout.append(chunk);
        if (!m_procParseStatusJson)
            appendLog(QString::fromUtf8(chunk).trimmed());
    });
    connect(&m_proc, &QProcess::readyReadStandardError, this, [this] {
        const QByteArray chunk = m_proc.readAllStandardError();
        appendLog(QString::fromUtf8(chunk).trimmed());
    });
    connect(&m_proc, qOverload<int, QProcess::ExitStatus>(&QProcess::finished), this,
            [this](int code, QProcess::ExitStatus status) {
                const bool ok = (status == QProcess::NormalExit && code == 0);
                const QString finishedAction = m_busyAction;
                const bool parseJson = m_procParseStatusJson;
                const bool reloadUp = m_procReloadUpstream;
                const bool reloadLoc = m_procReloadLocal;
                const QByteArray captured = m_procStdout;

                m_procStdout.clear();
                m_procParseStatusJson = false;
                m_procReloadUpstream = false;
                m_procReloadLocal = false;
                m_procLocker.reset();
                m_busy = false;
                m_busyAction.clear();
                emit busyChanged();

                if (parseJson && ok) {
                    const QJsonDocument doc = QJsonDocument::fromJson(captured);
                    if (doc.isObject()) {
                        const QVariantMap parsed = doc.object().toVariantMap();
                        const QVariantMap upd = parsed.value("update").toMap();
                        m_cachedUpdateInfo = upd;
                        const QString st = upd.value("state").toString();
                        const QString rem = upd.value("remote_head").toString().left(10);
                        appendLog(QStringLiteral("Upstream check: state=%1 remote=%2")
                                      .arg(st.isEmpty() ? "unknown" : st, rem.isEmpty() ? "n/a" : rem));
                        computeStatus(upd);
                        setNotice(QStringLiteral("Upstream status: %1").arg(st));
                    }
                } else {
                    appendLog(ok ? QStringLiteral("%1 finished cleanly.").arg(finishedAction)
                                 : QStringLiteral("%1 failed (exit %2).").arg(finishedAction).arg(code));
                    if (reloadUp) {
                        loadPacksFromRegistry();
                        openActivePackDatabases();
                        loadUpstreamCategories();
                        reloadUpstreamList();
                        loadSelectedUpstreamDetail();
                    }
                    if (reloadLoc) {
                        openActivePackDatabases();
                        reloadLocalList();
                        loadSelectedLocalDetail();
                        loadSelectedUpstreamDetail();
                    }
                    computeStatus(m_cachedUpdateInfo);
                    setNotice(ok ? QStringLiteral("%1 complete").arg(finishedAction)
                                 : QStringLiteral("%1 failed (exit %2)").arg(finishedAction).arg(code));
                }
            });

    initRegistry();
    seedDefaultPackIfEmpty();
    loadPacksFromRegistry();
    if (!m_packRecords.isEmpty())
        selectPack(m_packRecords.first().id);
    else
        computeStatus();
}

Backend::~Backend() {
    if (m_proc.state() != QProcess::NotRunning) {
        m_proc.kill();
        m_proc.waitForFinished(1000);
    }
    closeActivePackDatabases();
    if (QSqlDatabase::contains(m_regConnName))
        QSqlDatabase::removeDatabase(m_regConnName);
}

void Backend::initRegistry() {
    const QFileInfo fi(m_registryPath);
    QDir().mkpath(fi.absolutePath());
    QSqlDatabase db = QSqlDatabase::addDatabase("QSQLITE", m_regConnName);
    db.setDatabaseName(m_registryPath);
    if (!db.open())
        return;
    QSqlQuery q(db);
    q.exec("PRAGMA busy_timeout = 5000");
    q.exec("PRAGMA journal_mode = WAL");
    q.exec(
        "CREATE TABLE IF NOT EXISTS packs ("
        "  id TEXT PRIMARY KEY,"
        "  name TEXT NOT NULL,"
        "  description TEXT NOT NULL DEFAULT '',"
        "  upstream_db TEXT NOT NULL,"
        "  local_db TEXT NOT NULL,"
        "  cli_path TEXT NOT NULL DEFAULT '',"
        "  repo_dir TEXT NOT NULL DEFAULT '',"
        "  upstream_repo TEXT NOT NULL DEFAULT '',"
        "  expected_routers TEXT NOT NULL DEFAULT '',"
        "  updated_at TEXT NOT NULL"
        ")");
}

void Backend::seedDefaultPackIfEmpty() {
    QSqlDatabase db = QSqlDatabase::database(m_regConnName);
    if (!db.isOpen())
        return;
    QSqlQuery countQ(db);
    if (countQ.exec("SELECT count(*) FROM packs") && countQ.next() && countQ.value(0).toInt() > 0)
        return;

    // Locate an installed or repo-adjacent Omarchy upstream.db automatically.
    QStringList candidates;
    if (const QString env = qEnvironmentVariable("TDOS_UPSTREAM_DB"); !env.isEmpty())
        candidates << env;
    candidates << (QDir::homePath() + "/.agents/skills/this-device-and-os/data/upstream.db");
    const QString appDir = QCoreApplication::applicationDirPath();
    candidates << QDir::cleanPath(appDir + "/../../opinionated-omarchy/this-device-and-os/data/upstream.db");
    candidates << QDir::cleanPath(QDir::currentPath() + "/opinionated-omarchy/this-device-and-os/data/upstream.db");
    candidates << QDir::cleanPath(QDir::currentPath() + "/../opinionated-omarchy/this-device-and-os/data/upstream.db");

    QString foundUp;
    for (const QString &cand : candidates) {
        if (QFileInfo::exists(cand)) {
            foundUp = QFileInfo(cand).canonicalFilePath();
            break;
        }
    }
    if (foundUp.isEmpty())
        return;

    const QFileInfo upFi(foundUp);
    const QString skillDir = QDir::cleanPath(upFi.absolutePath() + "/..");
    QString cliPath = skillDir + "/scripts/tdos";
    if (!QFileInfo::exists(cliPath)) {
        const QString homeBin = QDir::homePath() + "/.local/bin/tdos";
        if (QFileInfo::exists(homeBin))
            cliPath = homeBin;
        else
            cliPath.clear();
    }
    QString repoDir;
    const QString maybeRepo = QDir::cleanPath(skillDir + "/../..");
    if (QFileInfo::exists(maybeRepo + "/.git") && QFileInfo::exists(maybeRepo + "/opinionated-omarchy/build_upstream.py"))
        repoDir = maybeRepo;

    const QString xdg = qEnvironmentVariable("XDG_DATA_HOME");
    const QString localBase = xdg.isEmpty() ? (QDir::homePath() + "/.local/share") : xdg;
    const QString localDirEnv = qEnvironmentVariable("TDOS_LOCAL_DIR");
    const QString localDb = (localDirEnv.isEmpty() ? (localBase + "/this-device-and-os") : localDirEnv) + "/local.db";

    addPack(
        "omarchy",
        "Omarchy",
        "Audited Omarchy troubleshooting corpus, stock skills, and Luddite Scout.",
        foundUp,
        localDb,
        cliPath,
        repoDir,
        "TechLuddite/opinionated-omarchy");
}

void Backend::loadPacksFromRegistry() {
    m_packRecords.clear();
    m_packs.clear();
    QSqlDatabase db = QSqlDatabase::database(m_regConnName);
    if (!db.isOpen()) {
        emit packsChanged();
        return;
    }
    QSqlQuery q(db);
    if (q.exec("SELECT id, name, description, upstream_db, local_db, cli_path, repo_dir, upstream_repo, expected_routers "
               "FROM packs ORDER BY name ASC, id ASC")) {
        while (q.next()) {
            PackRecord rec;
            rec.id = q.value(0).toString();
            rec.name = q.value(1).toString();
            rec.description = q.value(2).toString();
            rec.upstreamDb = q.value(3).toString();
            rec.localDb = q.value(4).toString();
            rec.cliPath = q.value(5).toString();
            rec.repoDir = q.value(6).toString();
            rec.upstreamRepo = q.value(7).toString();
            rec.expectedRouters = q.value(8).toString();
            m_packRecords << rec;
            m_packs << QVariantMap{
                {"id", rec.id},
                {"name", rec.name},
                {"description", rec.description},
                {"upstreamDb", rec.upstreamDb},
                {"localDb", rec.localDb},
                {"cliPath", rec.cliPath},
                {"repoDir", rec.repoDir},
                {"upstreamRepo", rec.upstreamRepo},
                {"upstreamExists", QFileInfo::exists(rec.upstreamDb)},
            };
        }
    }
    emit packsChanged();
}

bool Backend::addPack(const QString &id, const QString &name, const QString &description,
                      const QString &upstreamDb, const QString &localDb, const QString &cliPath,
                      const QString &repoDir, const QString &upstreamRepo) {
    const QString cleanId = slugify(id.trimmed().isEmpty() ? name : id);
    const QString cleanName = name.trimmed();
    const QString cleanUp = upstreamDb.trimmed();
    const QString cleanLoc = localDb.trimmed();
    if (cleanId.isEmpty() || cleanName.isEmpty() || cleanUp.isEmpty() || cleanLoc.isEmpty())
        return false;

    QSqlDatabase db = QSqlDatabase::database(m_regConnName);
    if (!db.isOpen())
        return false;

    const QString defaultRouters =
        cleanId == "omarchy"
            ? "this-device-and-os,omarchy-make-game,omarchy-make-app,omarchy-make-plugin,"
              "omarchy-make-theme,omarchy-diagnose-crash,omarchy-contribute,luddite-scout"
            : "";

    QSqlQuery q(db);
    q.prepare(
        "INSERT INTO packs(id, name, description, upstream_db, local_db, cli_path, repo_dir, upstream_repo, expected_routers, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET "
        "  name = excluded.name, description = excluded.description, upstream_db = excluded.upstream_db, "
        "  local_db = excluded.local_db, cli_path = excluded.cli_path, repo_dir = excluded.repo_dir, "
        "  upstream_repo = excluded.upstream_repo, updated_at = excluded.updated_at");
    q.addBindValue(cleanId);
    q.addBindValue(cleanName);
    q.addBindValue(description.trimmed());
    q.addBindValue(cleanUp);
    q.addBindValue(cleanLoc);
    q.addBindValue(cliPath.trimmed());
    q.addBindValue(repoDir.trimmed());
    q.addBindValue(upstreamRepo.trimmed());
    q.addBindValue(defaultRouters);
    q.addBindValue(utcNow());
    if (!q.exec())
        return false;

    loadPacksFromRegistry();
    selectPack(cleanId);
    setNotice(QStringLiteral("Saved pack %1").arg(cleanName));
    return true;
}

bool Backend::removePack(const QString &packId) {
    QSqlDatabase db = QSqlDatabase::database(m_regConnName);
    if (!db.isOpen() || packId.trimmed().isEmpty())
        return false;
    QSqlQuery q(db);
    q.prepare("DELETE FROM packs WHERE id = ?");
    q.addBindValue(packId.trimmed());
    if (!q.exec() || q.numRowsAffected() <= 0)
        return false;

    loadPacksFromRegistry();
    if (m_activePackId == packId) {
        if (!m_packRecords.isEmpty()) {
            selectPack(m_packRecords.first().id);
        } else {
            closeActivePackDatabases();
            m_activePackId.clear();
            m_activePackName.clear();
            m_activePack = PackRecord{};
            m_upstreamItems.clear();
            m_localItems.clear();
            m_selectedUpstream.clear();
            m_selectedLocal.clear();
            emit activePackChanged();
            emit upstreamListChanged();
            emit selectedUpstreamChanged();
            emit localListChanged();
            emit selectedLocalChanged();
            computeStatus();
        }
    }
    return true;
}

void Backend::selectPack(const QString &packId) {
    for (const PackRecord &rec : m_packRecords) {
        if (rec.id == packId) {
            m_activePack = rec;
            m_activePackId = rec.id;
            m_activePackName = rec.name;
            m_cachedUpdateInfo.clear();
            m_upstreamCategory.clear();
            m_upstreamStatusFilter.clear();
            m_upstreamSearch.clear();
            m_localSearch.clear();
            m_selectedUpstreamId.clear();
            m_selectedLocalId.clear();

            openActivePackDatabases();
            if (!m_hasProblems && m_hasSkills)
                m_upstreamSection = QStringLiteral("skills");
            else if (!m_hasProblems && m_hasAssets)
                m_upstreamSection = QStringLiteral("assets");
            else
                m_upstreamSection = QStringLiteral("corpus");

            loadUpstreamCategories();
            emit activePackChanged();
            emit upstreamFilterChanged();
            emit localFilterChanged();
            reloadUpstreamList();
            reloadLocalList();
            computeStatus();
            return;
        }
    }
}

void Backend::closeActivePackDatabases() {
    m_upstreamOpen = false;
    m_localOpen = false;
    if (QSqlDatabase::contains(m_upConnName)) {
        {
            QSqlDatabase db = QSqlDatabase::database(m_upConnName);
            db.close();
        }
        QSqlDatabase::removeDatabase(m_upConnName);
    }
    if (QSqlDatabase::contains(m_locConnName)) {
        {
            QSqlDatabase db = QSqlDatabase::database(m_locConnName);
            db.close();
        }
        QSqlDatabase::removeDatabase(m_locConnName);
    }
}

void Backend::openActivePackDatabases() {
    closeActivePackDatabases();
    m_hasProblems = false;
    m_hasSkills = false;
    m_hasAssets = false;

    if (!m_activePack.upstreamDb.isEmpty() && QFileInfo::exists(m_activePack.upstreamDb)) {
        QSqlDatabase up = QSqlDatabase::addDatabase("QSQLITE", m_upConnName);
        up.setDatabaseName(m_activePack.upstreamDb);
        up.setConnectOptions("QSQLITE_OPEN_READONLY");
        if (up.open()) {
            m_upstreamOpen = true;
            QSqlQuery q(up);
            QSet<QString> tables;
            if (q.exec("SELECT name FROM sqlite_master WHERE type='table'")) {
                while (q.next())
                    tables.insert(q.value(0).toString());
            }
            m_hasProblems = tables.contains("problems");
            m_hasSkills = tables.contains("skills") && tables.contains("skill_docs");
            m_hasAssets = tables.contains("assets");
        }
    }

    if (!m_activePack.localDb.isEmpty()) {
        const QFileInfo fi(m_activePack.localDb);
        if (fi.exists()) {
            QSqlDatabase loc = QSqlDatabase::addDatabase("QSQLITE", m_locConnName);
            loc.setDatabaseName(m_activePack.localDb);
            if (loc.open()) {
                m_localOpen = true;
                ensureLocalSchema();
            }
        }
    }
}

void Backend::ensureLocalSchema() {
    if (!m_localOpen) {
        if (m_activePack.localDb.isEmpty())
            return;
        const QFileInfo fi(m_activePack.localDb);
        QDir().mkpath(fi.absolutePath());
        if (QSqlDatabase::contains(m_locConnName))
            QSqlDatabase::removeDatabase(m_locConnName);
        QSqlDatabase loc = QSqlDatabase::addDatabase("QSQLITE", m_locConnName);
        loc.setDatabaseName(m_activePack.localDb);
        if (!loc.open())
            return;
        m_localOpen = true;
    }

    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    QSqlQuery q(loc);
    q.exec("PRAGMA busy_timeout = 5000");
    q.exec("PRAGMA journal_mode = WAL");
    q.exec("CREATE TABLE IF NOT EXISTS local_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)");
    q.exec(
        "CREATE TABLE IF NOT EXISTS local_entries ("
        "  id TEXT PRIMARY KEY,"
        "  kind TEXT NOT NULL CHECK (kind IN ('override', 'device', 'logbook')),"
        "  title TEXT NOT NULL,"
        "  summary TEXT,"
        "  body TEXT NOT NULL,"
        "  tags TEXT,"
        "  supersedes TEXT,"
        "  source_slug TEXT NOT NULL DEFAULT '',"
        "  relation TEXT NOT NULL DEFAULT '' CHECK (relation IN ('', 'override', 'clone', 'note')),"
        "  created_at TEXT NOT NULL,"
        "  updated_at TEXT NOT NULL,"
        "  active INTEGER NOT NULL DEFAULT 1"
        ")");
    QSet<QString> cols;
    if (q.exec("PRAGMA table_info(local_entries)")) {
        while (q.next())
            cols.insert(q.value(1).toString());
    }
    if (!cols.contains("source_slug"))
        q.exec("ALTER TABLE local_entries ADD COLUMN source_slug TEXT NOT NULL DEFAULT ''");
    if (!cols.contains("relation"))
        q.exec("ALTER TABLE local_entries ADD COLUMN relation TEXT NOT NULL DEFAULT ''");
    q.exec("CREATE INDEX IF NOT EXISTS idx_local_kind_active ON local_entries(kind, active)");
    q.exec("CREATE INDEX IF NOT EXISTS idx_local_source_slug ON local_entries(source_slug)");
    q.exec(
        "CREATE VIRTUAL TABLE IF NOT EXISTS local_fts USING fts5("
        "  title, summary, supersedes, tags, body, entry_id UNINDEXED,"
        "  tokenize = 'unicode61 remove_diacritics 2'"
        ")");
    q.exec("INSERT OR REPLACE INTO local_meta(key, value) VALUES ('schema_version', '2')");
}

void Backend::loadUpstreamCategories() {
    m_upstreamCategories.clear();
    m_upstreamCategories << QVariantMap{{"key", ""}, {"label", "All categories"}, {"count", 0}};
    if (!m_upstreamOpen || !m_hasProblems)
        return;

    QSqlDatabase up = QSqlDatabase::database(m_upConnName);
    QSqlQuery q(up);
    int total = 0;
    if (q.exec("SELECT c.key, c.label, count(p.id) FROM categories c "
               "LEFT JOIN problems p ON p.category = c.key "
               "GROUP BY c.key, c.label ORDER BY c.label ASC")) {
        while (q.next()) {
            const int cnt = q.value(2).toInt();
            total += cnt;
            m_upstreamCategories << QVariantMap{
                {"key", q.value(0).toString()},
                {"label", q.value(1).toString()},
                {"count", cnt},
            };
        }
    }
    if (!m_upstreamCategories.isEmpty()) {
        QVariantMap first = m_upstreamCategories[0].toMap();
        first["count"] = total;
        m_upstreamCategories[0] = first;
    }
}

void Backend::setUpstreamSection(const QString &section) {
    if (m_upstreamSection == section)
        return;
    m_upstreamSection = section;
    m_selectedUpstreamId.clear();
    emit upstreamFilterChanged();
    reloadUpstreamList();
}

void Backend::setUpstreamSearch(const QString &query) {
    if (m_upstreamSearch == query)
        return;
    m_upstreamSearch = query;
    emit upstreamFilterChanged();
    reloadUpstreamList();
}

void Backend::setUpstreamCategory(const QString &category) {
    if (m_upstreamCategory == category)
        return;
    m_upstreamCategory = category;
    emit upstreamFilterChanged();
    reloadUpstreamList();
}

void Backend::setUpstreamStatusFilter(const QString &status) {
    if (m_upstreamStatusFilter == status)
        return;
    m_upstreamStatusFilter = status;
    emit upstreamFilterChanged();
    reloadUpstreamList();
}

QString Backend::buildFtsExpr(const QString &raw, bool requireAll) const {
    const QStringList toks = queryTokens(raw);
    if (toks.isEmpty())
        return {};
    QStringList quoted;
    for (QString t : toks) {
        t.replace('"', "\"\"");
        quoted << ('"' + t + '"');
    }
    return quoted.join(requireAll ? " AND " : " OR ");
}

void Backend::reloadUpstreamList() {
    m_upstreamItems.clear();
    m_upstreamTotalCount = 0;
    if (!m_upstreamOpen) {
        emit upstreamListChanged();
        loadSelectedUpstreamDetail();
        return;
    }

    QSqlDatabase up = QSqlDatabase::database(m_upConnName);
    QSqlQuery q(up);

    // Preload set of linked upstream slugs so list rows show a subtle link badge.
    QSet<QString> linkedSlugs;
    if (m_localOpen) {
        QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
        QSqlQuery lq(loc);
        if (lq.exec("SELECT DISTINCT source_slug FROM local_entries WHERE active = 1 AND source_slug != ''")) {
            while (lq.next()) {
                const QString s = lq.value(0).toString();
                linkedSlugs.insert(s);
                if (s.startsWith("corpus:"))
                    linkedSlugs.insert(s.mid(7));
            }
        }
    }

    if (m_upstreamSection == "corpus" && m_hasProblems) {
        const QString ftsAnd = buildFtsExpr(m_upstreamSearch, true);
        const QString ftsOr = buildFtsExpr(m_upstreamSearch, false);

        auto runQuery = [&](const QString &matchExpr, QSet<QString> &seen) {
            QStringList where;
            QVariantList binds;
            QString sql;
            if (!matchExpr.isEmpty()) {
                sql = "SELECT p.slug, p.title, p.category, p.severity, p.audit_status, p.danger, p.checked_against, p.symptom "
                      "FROM problems_fts f JOIN problems p ON p.id = f.problem_id "
                      "WHERE problems_fts MATCH ? ";
                binds << matchExpr;
            } else {
                sql = "SELECT p.slug, p.title, p.category, p.severity, p.audit_status, p.danger, p.checked_against, p.symptom "
                      "FROM problems p ";
            }
            if (!m_upstreamCategory.isEmpty()) {
                where << "p.category = ?";
                binds << m_upstreamCategory;
            }
            if (m_upstreamStatusFilter == "danger") {
                where << "p.danger IS NOT NULL AND p.danger != ''";
            } else if (m_upstreamStatusFilter == "unaudited") {
                where << "p.audit_status IN ('unaudited', 'gapfill-unaudited')";
            } else if (!m_upstreamStatusFilter.isEmpty()) {
                where << "p.audit_status = ?";
                binds << m_upstreamStatusFilter;
            }
            if (!where.isEmpty())
                sql += (!matchExpr.isEmpty() ? " AND " : " WHERE ") + where.join(" AND ");
            sql += !matchExpr.isEmpty()
                       ? " ORDER BY bm25(problems_fts, 10.0, 6.0, 3.0, 0.7, 2.0) LIMIT 120"
                       : " ORDER BY CASE p.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, p.slug ASC LIMIT 250";

            QSqlQuery cq(up);
            cq.prepare(sql);
            for (const QVariant &b : binds)
                cq.addBindValue(b);
            if (!cq.exec())
                return;
            while (cq.next()) {
                const QString slug = cq.value(0).toString();
                if (seen.contains(slug))
                    continue;
                seen.insert(slug);
                const QString title = cq.value(1).toString();
                const QString symptom = cq.value(7).toString();
                m_upstreamItems << QVariantMap{
                    {"id", "corpus:" + slug},
                    {"slug", slug},
                    {"title", title.isEmpty() ? firstNonEmptyLine(symptom, 80) : title},
                    {"subtitle", cq.value(2).toString()},
                    {"severity", cq.value(3).toString()},
                    {"auditStatus", cq.value(4).toString()},
                    {"hasDanger", !cq.value(5).toString().isEmpty()},
                    {"checkedAgainst", cq.value(6).toString()},
                    {"hasLocalLink", linkedSlugs.contains(slug)},
                    {"kind", "corpus"},
                };
            }
        };

        QSet<QString> seen;
        if (!ftsAnd.isEmpty()) {
            runQuery(ftsAnd, seen);
            if (m_upstreamItems.size() < 40 && ftsOr != ftsAnd)
                runQuery(ftsOr, seen);
        } else {
            runQuery({}, seen);
        }
        QSqlQuery totalQ(up);
        if (totalQ.exec("SELECT count(*) FROM problems") && totalQ.next())
            m_upstreamTotalCount = totalQ.value(0).toInt();
    } else if (m_upstreamSection == "skills" && m_hasSkills) {
        const QString searchLow = m_upstreamSearch.trimmed().toLower();
        if (q.exec("SELECT d.skill_name, d.filename, length(d.body), s.description "
                   "FROM skill_docs d JOIN skills s ON s.name = d.skill_name "
                   "ORDER BY d.skill_name ASC, CASE WHEN d.filename='SKILL.md' THEN 0 ELSE 1 END, d.filename ASC")) {
            while (q.next()) {
                const QString sk = q.value(0).toString();
                const QString fn = q.value(1).toString();
                const int len = q.value(2).toInt();
                const QString desc = q.value(3).toString();
                const QString fullId = QStringLiteral("skill:%1/%2").arg(sk, fn);
                if (!searchLow.isEmpty()
                    && !sk.toLower().contains(searchLow)
                    && !fn.toLower().contains(searchLow)
                    && !desc.toLower().contains(searchLow)) {
                    continue;
                }
                m_upstreamItems << QVariantMap{
                    {"id", fullId},
                    {"slug", fullId},
                    {"title", QStringLiteral("%1 / %2").arg(sk, fn)},
                    {"subtitle", QStringLiteral("%1 KB").arg(QString::number(len / 1024.0, 'f', 1))},
                    {"severity", ""},
                    {"auditStatus", "ok"},
                    {"hasDanger", false},
                    {"checkedAgainst", ""},
                    {"hasLocalLink", linkedSlugs.contains(fullId)},
                    {"kind", "skill"},
                };
            }
        }
        m_upstreamTotalCount = m_upstreamItems.size();
    } else if (m_upstreamSection == "assets" && m_hasAssets) {
        const QString searchLow = m_upstreamSearch.trimmed().toLower();
        if (q.exec("SELECT name, skill_name, filename, mode, size, sha256 FROM assets ORDER BY name ASC")) {
            while (q.next()) {
                const QString name = q.value(0).toString();
                if (!searchLow.isEmpty() && !name.toLower().contains(searchLow))
                    continue;
                m_upstreamItems << QVariantMap{
                    {"id", "asset:" + name},
                    {"slug", "asset:" + name},
                    {"title", name},
                    {"subtitle", QStringLiteral("%1 B · %2").arg(q.value(4).toInt()).arg(q.value(5).toString().left(12))},
                    {"severity", ""},
                    {"auditStatus", "ok"},
                    {"hasDanger", false},
                    {"checkedAgainst", ""},
                    {"hasLocalLink", false},
                    {"kind", "asset"},
                };
            }
        }
        m_upstreamTotalCount = m_upstreamItems.size();
    }

    // Preserve selection if still visible; otherwise select the first match.
    bool stillPresent = false;
    for (const QVariant &v : m_upstreamItems) {
        if (v.toMap().value("id").toString() == m_selectedUpstreamId) {
            stillPresent = true;
            break;
        }
    }
    if (!stillPresent)
        m_selectedUpstreamId = m_upstreamItems.isEmpty() ? QString() : m_upstreamItems.first().toMap().value("id").toString();

    emit upstreamListChanged();
    loadSelectedUpstreamDetail();
}

void Backend::selectUpstream(const QString &itemId) {
    if (m_selectedUpstreamId == itemId && !m_selectedUpstream.isEmpty())
        return;
    m_selectedUpstreamId = itemId;
    loadSelectedUpstreamDetail();
}

bool Backend::openUpstreamBySlug(const QString &slug) {
    const QString s = slug.trimmed();
    if (s.isEmpty() || !m_upstreamOpen)
        return false;
    if (s.startsWith("skill:")) {
        m_upstreamSection = QStringLiteral("skills");
        m_upstreamSearch.clear();
        m_selectedUpstreamId = s;
        emit upstreamFilterChanged();
        reloadUpstreamList();
        return !m_selectedUpstream.isEmpty();
    }
    const QString bare = s.startsWith("corpus:") ? s.mid(7) : s;
    m_upstreamSection = QStringLiteral("corpus");
    m_upstreamCategory.clear();
    m_upstreamStatusFilter.clear();
    m_upstreamSearch.clear();
    m_selectedUpstreamId = "corpus:" + bare;
    emit upstreamFilterChanged();
    reloadUpstreamList();
    // If record wasn't in the first 250 default rows, search directly for its slug.
    if (m_selectedUpstream.value("slug").toString() != bare) {
        m_upstreamSearch = bare;
        m_selectedUpstreamId = "corpus:" + bare;
        emit upstreamFilterChanged();
        reloadUpstreamList();
    }
    return m_selectedUpstream.value("slug").toString() == bare;
}

QVariantList Backend::linkedLocalEntriesFor(const QString &slug) const {
    QVariantList out;
    if (!m_localOpen || slug.isEmpty())
        return out;
    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    QSqlQuery q(loc);
    q.prepare("SELECT id, kind, relation, title, active FROM local_entries "
              "WHERE source_slug IN (?, ?) ORDER BY active DESC, kind ASC, id ASC");
    q.addBindValue(slug);
    q.addBindValue(slug.startsWith("corpus:") ? slug.mid(7) : ("corpus:" + slug));
    if (q.exec()) {
        while (q.next()) {
            out << QVariantMap{
                {"id", q.value(0).toString()},
                {"kind", q.value(1).toString()},
                {"relation", q.value(2).toString()},
                {"title", q.value(3).toString()},
                {"active", q.value(4).toInt() != 0},
            };
        }
    }
    return out;
}

void Backend::loadSelectedUpstreamDetail() {
    m_selectedUpstream.clear();
    if (!m_upstreamOpen || m_selectedUpstreamId.isEmpty()) {
        emit selectedUpstreamChanged();
        return;
    }

    QSqlDatabase up = QSqlDatabase::database(m_upConnName);
    if (m_selectedUpstreamId.startsWith("corpus:") && m_hasProblems) {
        const QString slug = m_selectedUpstreamId.mid(7);
        QSqlQuery q(up);
        q.prepare("SELECT id, slug, title, category, symptom, cause, fix, verify, severity, "
                  "frequency, danger, audit_status, audit_confidence, audit_note, cause_reconciled, checked_against "
                  "FROM problems WHERE slug = ?");
        q.addBindValue(slug);
        if (q.exec() && q.next()) {
            const int pid = q.value(0).toInt();
            QStringList tags;
            QSqlQuery tq(up);
            tq.prepare("SELECT tag FROM problem_tags WHERE problem_id = ? ORDER BY tag ASC");
            tq.addBindValue(pid);
            if (tq.exec()) {
                while (tq.next())
                    tags << tq.value(0).toString();
            }
            QStringList sources;
            QSqlQuery sq(up);
            sq.prepare("SELECT url FROM problem_sources WHERE problem_id = ?");
            sq.addBindValue(pid);
            if (sq.exec()) {
                while (sq.next())
                    sources << sq.value(0).toString();
            }
            m_selectedUpstream = QVariantMap{
                {"id", m_selectedUpstreamId},
                {"kind", "corpus"},
                {"slug", slug},
                {"title", q.value(2).toString().isEmpty() ? slug : q.value(2).toString()},
                {"category", q.value(3).toString()},
                {"symptom", q.value(4).toString()},
                {"cause", q.value(5).toString()},
                {"fix", q.value(6).toString()},
                {"verify", q.value(7).toString()},
                {"severity", q.value(8).toString()},
                {"frequency", q.value(9).toString()},
                {"danger", q.value(10).toString()},
                {"auditStatus", q.value(11).toString()},
                {"auditConfidence", q.value(12).toString()},
                {"auditNote", q.value(13).toString()},
                {"causeReconciled", q.value(14).toString()},
                {"checkedAgainst", q.value(15).toString()},
                {"tags", tags.join(", ")},
                {"sources", sources},
                {"linkedLocal", linkedLocalEntriesFor(slug)},
            };
        }
    } else if (m_selectedUpstreamId.startsWith("skill:") && m_hasSkills) {
        const QString rest = m_selectedUpstreamId.mid(6);
        const int slash = rest.indexOf('/');
        const QString sk = slash >= 0 ? rest.left(slash) : rest;
        const QString fn = slash >= 0 ? rest.mid(slash + 1) : QStringLiteral("SKILL.md");
        QSqlQuery q(up);
        q.prepare("SELECT d.skill_name, d.filename, d.body, s.description "
                  "FROM skill_docs d JOIN skills s ON s.name = d.skill_name "
                  "WHERE d.skill_name = ? AND d.filename = ?");
        q.addBindValue(sk);
        q.addBindValue(fn);
        if (q.exec() && q.next()) {
            m_selectedUpstream = QVariantMap{
                {"id", m_selectedUpstreamId},
                {"kind", "skill"},
                {"slug", m_selectedUpstreamId},
                {"title", QStringLiteral("%1 / %2").arg(sk, fn)},
                {"category", sk},
                {"description", q.value(3).toString()},
                {"body", q.value(2).toString()},
                {"linkedLocal", linkedLocalEntriesFor(m_selectedUpstreamId)},
            };
        }
    } else if (m_selectedUpstreamId.startsWith("asset:") && m_hasAssets) {
        const QString name = m_selectedUpstreamId.mid(6);
        QSqlQuery q(up);
        q.prepare("SELECT name, skill_name, filename, mode, size, sha256, content FROM assets WHERE name = ?");
        q.addBindValue(name);
        if (q.exec() && q.next()) {
            const QByteArray raw = q.value(6).toByteArray();
            const QString preview = QString::fromUtf8(raw.left(12000));
            m_selectedUpstream = QVariantMap{
                {"id", m_selectedUpstreamId},
                {"kind", "asset"},
                {"slug", m_selectedUpstreamId},
                {"title", name},
                {"category", q.value(1).toString()},
                {"mode", QString::number(q.value(3).toInt(), 8)},
                {"sizeBytes", q.value(4).toInt()},
                {"sha256", q.value(5).toString()},
                {"body", preview + (raw.size() > 12000 ? "\n\n... (truncated preview)" : "")},
                {"linkedLocal", QVariantList{}},
            };
        }
    }

    emit selectedUpstreamChanged();
}

QVariantMap Backend::draftFromUpstream(const QString &itemId, const QString &mode) const {
    QVariantMap src = (itemId == m_selectedUpstreamId) ? m_selectedUpstream : QVariantMap{};
    if (src.isEmpty())
        return {};

    const QString slug = src.value("slug").toString();
    const QString upTitle = src.value("title").toString();
    const QString upKind = src.value("kind").toString();
    const QString cleanMode = mode.trimmed().toLower();

    if (cleanMode == "override") {
        QString body;
        if (upKind == "corpus") {
            body = QStringLiteral("Upstream advice (%1):\n%2\n\nOn this machine:\n")
                       .arg(slug, firstNonEmptyLine(src.value("fix").toString(), 200));
        } else {
            body = QStringLiteral("Overrides upstream guidance from %1.\n\nOn this machine:\n").arg(slug);
        }
        return QVariantMap{
            {"id", "override-" + slugify(slug).left(32)},
            {"kind", "override"},
            {"title", "Override: " + upTitle},
            {"summary", "Local override linked to " + slug},
            {"body", body},
            {"tags", normalizeTags(QStringLiteral("override %1").arg(src.value("category").toString()))},
            {"supersedes", slug},
            {"sourceSlug", slug},
            {"relation", "override"},
        };
    }

    if (cleanMode == "note") {
        const QString day = QDateTime::currentDateTimeUtc().toString("yyyy-MM-dd");
        return QVariantMap{
            {"id", QStringLiteral("log-%1-%2").arg(day, slugify(slug).left(24))},
            {"kind", "logbook"},
            {"title", "Note: " + upTitle},
            {"summary", "Local note linked to " + slug},
            {"body", QStringLiteral("Reference: %1\n\nApplied / observed on this machine:\n").arg(slug)},
            {"tags", normalizeTags(QStringLiteral("logbook note %1").arg(src.value("category").toString()))},
            {"supersedes", ""},
            {"sourceSlug", slug},
            {"relation", "note"},
        };
    }

    // Clone mode: copy upstream record or skill doc into a local editable entry.
    QString body;
    QString summary;
    if (upKind == "corpus") {
        QStringList parts;
        parts << ("SYMPTOM\n" + src.value("symptom").toString());
        if (!src.value("cause").toString().isEmpty())
            parts << ("CAUSE\n" + src.value("cause").toString());
        parts << ("FIX\n" + src.value("fix").toString());
        if (!src.value("verify").toString().isEmpty())
            parts << ("VERIFY\n" + src.value("verify").toString());
        body = parts.join("\n\n");
        summary = firstNonEmptyLine(src.value("symptom").toString(), 140);
    } else {
        body = src.value("body").toString();
        summary = "Cloned from " + slug;
    }
    return QVariantMap{
        {"id", "clone-" + slugify(slug).left(36)},
        {"kind", "device"},
        {"title", upTitle},
        {"summary", summary},
        {"body", body},
        {"tags", normalizeTags(QStringLiteral("device clone %1").arg(src.value("category").toString()))},
        {"supersedes", ""},
        {"sourceSlug", slug},
        {"relation", "clone"},
    };
}

void Backend::setLocalKindFilter(const QString &kind) {
    if (m_localKindFilter == kind)
        return;
    m_localKindFilter = kind;
    emit localFilterChanged();
    reloadLocalList();
}

void Backend::setLocalSearch(const QString &query) {
    if (m_localSearch == query)
        return;
    m_localSearch = query;
    emit localFilterChanged();
    reloadLocalList();
}

void Backend::reloadLocalList() {
    m_localItems.clear();
    if (!m_localOpen) {
        emit localListChanged();
        loadSelectedLocalDetail();
        return;
    }

    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    QSqlQuery q(loc);
    QStringList where;
    QVariantList binds;
    const QString fts = buildFtsExpr(m_localSearch, false);

    QString sql;
    if (!fts.isEmpty()) {
        sql = "SELECT e.id, e.kind, e.title, e.summary, e.source_slug, e.relation, e.updated_at, e.active, e.supersedes "
              "FROM local_fts f JOIN local_entries e ON e.id = f.entry_id "
              "WHERE local_fts MATCH ? ";
        binds << fts;
    } else {
        sql = "SELECT e.id, e.kind, e.title, e.summary, e.source_slug, e.relation, e.updated_at, e.active, e.supersedes "
              "FROM local_entries e ";
    }

    if (m_localKindFilter == "archived") {
        where << "e.active = 0";
    } else {
        where << "e.active = 1";
        if (m_localKindFilter == "override" || m_localKindFilter == "device" || m_localKindFilter == "logbook") {
            where << "e.kind = ?";
            binds << m_localKindFilter;
        }
    }

    if (!where.isEmpty())
        sql += (!fts.isEmpty() ? " AND " : " WHERE ") + where.join(" AND ");
    sql += " ORDER BY CASE e.kind WHEN 'override' THEN 0 WHEN 'device' THEN 1 ELSE 2 END, e.updated_at DESC, e.id ASC";

    q.prepare(sql);
    for (const QVariant &b : binds)
        q.addBindValue(b);

    if (q.exec()) {
        while (q.next()) {
            m_localItems << QVariantMap{
                {"id", q.value(0).toString()},
                {"kind", q.value(1).toString()},
                {"title", q.value(2).toString()},
                {"summary", q.value(3).toString()},
                {"sourceSlug", q.value(4).toString()},
                {"relation", q.value(5).toString()},
                {"updatedAt", q.value(6).toString()},
                {"active", q.value(7).toInt() != 0},
                {"supersedes", q.value(8).toString()},
            };
        }
    }

    bool stillPresent = false;
    for (const QVariant &v : m_localItems) {
        if (v.toMap().value("id").toString() == m_selectedLocalId) {
            stillPresent = true;
            break;
        }
    }
    if (!stillPresent)
        m_selectedLocalId = m_localItems.isEmpty() ? QString() : m_localItems.first().toMap().value("id").toString();

    emit localListChanged();
    loadSelectedLocalDetail();
}

void Backend::selectLocal(const QString &entryId) {
    if (m_selectedLocalId == entryId && !m_selectedLocal.isEmpty())
        return;
    m_selectedLocalId = entryId;
    loadSelectedLocalDetail();
}

void Backend::loadSelectedLocalDetail() {
    m_selectedLocal.clear();
    if (!m_localOpen || m_selectedLocalId.isEmpty()) {
        emit selectedLocalChanged();
        return;
    }
    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    QSqlQuery q(loc);
    q.prepare("SELECT id, kind, title, summary, body, tags, supersedes, source_slug, relation, created_at, updated_at, active "
              "FROM local_entries WHERE id = ?");
    q.addBindValue(m_selectedLocalId);
    if (q.exec() && q.next()) {
        m_selectedLocal = QVariantMap{
            {"id", q.value(0).toString()},
            {"kind", q.value(1).toString()},
            {"title", q.value(2).toString()},
            {"summary", q.value(3).toString()},
            {"body", q.value(4).toString()},
            {"tags", q.value(5).toString()},
            {"supersedes", q.value(6).toString()},
            {"sourceSlug", q.value(7).toString()},
            {"relation", q.value(8).toString()},
            {"createdAt", q.value(9).toString()},
            {"updatedAt", q.value(10).toString()},
            {"active", q.value(11).toInt() != 0},
        };
    }
    emit selectedLocalChanged();
}

QString Backend::saveLocalEntry(const QString &id, const QString &kind, const QString &title,
                                const QString &summary, const QString &body, const QString &tags,
                                const QString &supersedes, const QString &sourceSlug,
                                const QString &relation) {
    const QString cleanTitle = title.trimmed();
    const QString cleanBody = body.trimmed();
    if (cleanTitle.isEmpty() || cleanBody.isEmpty())
        return {};
    const QString cleanKind = (kind == "override" || kind == "device" || kind == "logbook") ? kind : QStringLiteral("logbook");
    const QString cleanRel = (relation == "override" || relation == "clone" || relation == "note") ? relation : QString();
    QString cleanId = slugify(id.trimmed());
    if (cleanId.isEmpty()) {
        if (cleanKind == "logbook") {
            const QString day = QDateTime::currentDateTimeUtc().toString("yyyy-MM-dd");
            cleanId = QStringLiteral("log-%1-%2").arg(day, slugify(cleanTitle).left(32));
        } else {
            cleanId = QStringLiteral("%1-%2").arg(cleanKind, slugify(cleanTitle).left(36));
        }
    }

    ensureLocalSchema();
    if (!m_localOpen)
        return {};

    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    const QString now = utcNow();
    const QString cleanSummary = summary.trimmed().isEmpty() ? firstNonEmptyLine(cleanBody, 140) : summary.trimmed();
    const QString cleanTags = normalizeTags(tags.trimmed().isEmpty() ? cleanKind : tags);
    const QString cleanSup = supersedes.trimmed();
    const QString cleanSrc = sourceSlug.trimmed();

    if (!loc.transaction())
        return {};

    QSqlQuery q(loc);
    q.prepare(
        "INSERT INTO local_entries(id, kind, title, summary, body, tags, supersedes, source_slug, relation, created_at, updated_at, active) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1) "
        "ON CONFLICT(id) DO UPDATE SET "
        "  kind = excluded.kind, title = excluded.title, summary = excluded.summary, body = excluded.body, "
        "  tags = excluded.tags, supersedes = excluded.supersedes, source_slug = excluded.source_slug, "
        "  relation = excluded.relation, updated_at = excluded.updated_at, active = 1");
    q.addBindValue(cleanId);
    q.addBindValue(cleanKind);
    q.addBindValue(cleanTitle);
    q.addBindValue(cleanSummary);
    q.addBindValue(cleanBody);
    q.addBindValue(cleanTags);
    q.addBindValue(cleanSup);
    q.addBindValue(cleanSrc);
    q.addBindValue(cleanRel);
    q.addBindValue(now);
    q.addBindValue(now);
    if (!q.exec()) {
        loc.rollback();
        return {};
    }

    QSqlQuery delFts(loc);
    delFts.prepare("DELETE FROM local_fts WHERE entry_id = ?");
    delFts.addBindValue(cleanId);
    delFts.exec();

    QSqlQuery insFts(loc);
    insFts.prepare("INSERT INTO local_fts(title, summary, supersedes, tags, body, entry_id) VALUES (?, ?, ?, ?, ?, ?)");
    insFts.addBindValue(cleanTitle);
    insFts.addBindValue(cleanSummary);
    insFts.addBindValue(cleanSup);
    insFts.addBindValue(cleanTags);
    insFts.addBindValue(cleanBody);
    insFts.addBindValue(cleanId);
    insFts.exec();

    if (!loc.commit()) {
        loc.rollback();
        return {};
    }

    m_selectedLocalId = cleanId;
    if (m_localKindFilter == "archived") {
        m_localKindFilter = QStringLiteral("all");
        emit localFilterChanged();
    }
    reloadLocalList();
    reloadUpstreamList();
    computeStatus(m_cachedUpdateInfo);
    setNotice(QStringLiteral("Saved local:%1").arg(cleanId));
    return cleanId;
}

bool Backend::setLocalActive(const QString &entryId, bool active) {
    if (!m_localOpen || entryId.trimmed().isEmpty())
        return false;
    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    if (!loc.transaction())
        return false;

    QSqlQuery sel(loc);
    sel.prepare("SELECT id, title, summary, supersedes, tags, body FROM local_entries WHERE id = ?");
    sel.addBindValue(entryId);
    if (!sel.exec() || !sel.next()) {
        loc.rollback();
        return false;
    }

    QSqlQuery upd(loc);
    upd.prepare("UPDATE local_entries SET active = ?, updated_at = ? WHERE id = ?");
    upd.addBindValue(active ? 1 : 0);
    upd.addBindValue(utcNow());
    upd.addBindValue(entryId);
    if (!upd.exec()) {
        loc.rollback();
        return false;
    }

    QSqlQuery delFts(loc);
    delFts.prepare("DELETE FROM local_fts WHERE entry_id = ?");
    delFts.addBindValue(entryId);
    delFts.exec();
    if (active) {
        QSqlQuery insFts(loc);
        insFts.prepare("INSERT INTO local_fts(title, summary, supersedes, tags, body, entry_id) VALUES (?, ?, ?, ?, ?, ?)");
        insFts.addBindValue(sel.value(1));
        insFts.addBindValue(sel.value(2));
        insFts.addBindValue(sel.value(3));
        insFts.addBindValue(sel.value(4));
        insFts.addBindValue(sel.value(5));
        insFts.addBindValue(entryId);
        insFts.exec();
    }

    if (!loc.commit()) {
        loc.rollback();
        return false;
    }

    reloadLocalList();
    reloadUpstreamList();
    computeStatus(m_cachedUpdateInfo);
    setNotice(active ? QStringLiteral("Restored local:%1").arg(entryId)
                     : QStringLiteral("Archived local:%1").arg(entryId));
    return true;
}

bool Backend::deleteLocalEntry(const QString &entryId) {
    if (!m_localOpen || entryId.trimmed().isEmpty())
        return false;
    QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
    if (!loc.transaction())
        return false;
    QSqlQuery del(loc);
    del.prepare("DELETE FROM local_entries WHERE id = ?");
    del.addBindValue(entryId);
    if (!del.exec() || del.numRowsAffected() <= 0) {
        loc.rollback();
        return false;
    }
    QSqlQuery delFts(loc);
    delFts.prepare("DELETE FROM local_fts WHERE entry_id = ?");
    delFts.addBindValue(entryId);
    delFts.exec();
    if (!loc.commit()) {
        loc.rollback();
        return false;
    }

    if (m_selectedLocalId == entryId)
        m_selectedLocalId.clear();
    reloadLocalList();
    reloadUpstreamList();
    computeStatus(m_cachedUpdateInfo);
    setNotice(QStringLiteral("Deleted local:%1").arg(entryId));
    return true;
}

QString Backend::computeFileSha256(const QString &path) const {
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return {};
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&f))
        return {};
    return QString::fromLatin1(hash.result().toHex());
}

bool Backend::quickCheckDb(const QString &path) const {
    if (!QFileInfo::exists(path))
        return false;
    const QString tmpName = QStringLiteral("opinionated_chk_%1").arg(g_connSeq.fetch_add(1));
    bool ok = false;
    {
        QSqlDatabase db = QSqlDatabase::addDatabase("QSQLITE", tmpName);
        db.setDatabaseName(path);
        db.setConnectOptions("QSQLITE_OPEN_READONLY");
        if (db.open()) {
            QSqlQuery q(db);
            if (q.exec("PRAGMA quick_check") && q.next())
                ok = (q.value(0).toString() == "ok");
            db.close();
        }
    }
    QSqlDatabase::removeDatabase(tmpName);
    return ok;
}

void Backend::computeStatus(const QVariantMap &remoteUpdateOverride) {
    const QFileInfo upFi(m_activePack.upstreamDb);
    const bool upExists = upFi.exists();
    const bool upOk = upExists && quickCheckDb(m_activePack.upstreamDb);
    const QString upSha = upExists ? computeFileSha256(m_activePack.upstreamDb) : QString();

    QVariantMap meta;
    if (m_upstreamOpen) {
        QSqlDatabase up = QSqlDatabase::database(m_upConnName);
        QSqlQuery q(up);
        if (q.exec("SELECT key, value FROM meta")) {
            while (q.next())
                meta.insert(q.value(0).toString(), q.value(1).toString());
        }
    }

    const QFileInfo locFi(m_activePack.localDb);
    const bool locExists = locFi.exists();
    const bool locOk = !locExists || quickCheckDb(m_activePack.localDb);
    int nOv = 0, nDev = 0, nLog = 0, nArch = 0, nLinked = 0;
    if (m_localOpen) {
        QSqlDatabase loc = QSqlDatabase::database(m_locConnName);
        QSqlQuery q(loc);
        if (q.exec("SELECT kind, count(*) FROM local_entries WHERE active = 1 GROUP BY kind")) {
            while (q.next()) {
                const QString k = q.value(0).toString();
                if (k == "override") nOv = q.value(1).toInt();
                else if (k == "device") nDev = q.value(1).toInt();
                else if (k == "logbook") nLog = q.value(1).toInt();
            }
        }
        if (q.exec("SELECT count(*) FROM local_entries WHERE active = 0") && q.next())
            nArch = q.value(0).toInt();
        if (q.exec("SELECT count(*) FROM local_entries WHERE active = 1 AND source_slug != ''") && q.next())
            nLinked = q.value(0).toInt();
    }

    // Check installed routers if the pack defines expected routers.
    const QStringList expected = m_activePack.expectedRouters.split(',', Qt::SkipEmptyParts);
    const QString skillsDir = QDir::homePath() + "/.agents/skills";
    int installedRouters = 0;
    QStringList missingRouters;
    for (const QString &r : expected) {
        if (QFileInfo::exists(skillsDir + "/" + r + "/SKILL.md"))
            ++installedRouters;
        else
            missingRouters << r;
    }

    QVariantMap updateInfo = remoteUpdateOverride.isEmpty() ? m_cachedUpdateInfo : remoteUpdateOverride;
    const QString updateState = updateInfo.value("state", "unchecked").toString();

    QString health = QStringLiteral("healthy");
    if (!upExists || !upOk || !locOk)
        health = QStringLiteral("degraded");
    else if (!expected.isEmpty() && installedRouters < expected.size())
        health = QStringLiteral("incomplete-install");
    else if (updateState == "update-available" || updateState == "rebuild-needed")
        health = updateState;

    m_packStatus = QVariantMap{
        {"packId", m_activePack.id},
        {"packName", m_activePack.name},
        {"health", health},
        {"upstreamPath", m_activePack.upstreamDb},
        {"upstreamExists", upExists},
        {"upstreamSizeBytes", upExists ? upFi.size() : 0},
        {"upstreamSha256", upSha},
        {"upstreamIntegrityOk", upOk},
        {"omarchyVersion", meta.value("omarchy_version", "").toString()},
        {"gitCommit", meta.value("git_commit", "").toString()},
        {"builtAt", meta.value("built_at", "").toString()},
        {"corpusCount", meta.value("corpus_count", "0").toInt()},
        {"skillCount", meta.value("skill_count", "0").toInt()},
        {"docCount", meta.value("doc_count", "0").toInt()},
        {"assetCount", meta.value("asset_count", "0").toInt()},
        {"upstreamRepo", m_activePack.upstreamRepo},
        {"repoDir", m_activePack.repoDir},
        {"cliPath", m_activePack.cliPath},
        {"localPath", m_activePack.localDb},
        {"localExists", locExists},
        {"localSizeBytes", locExists ? locFi.size() : 0},
        {"localIntegrityOk", locOk},
        {"overrideCount", nOv},
        {"deviceCount", nDev},
        {"logbookCount", nLog},
        {"archivedCount", nArch},
        {"linkedCount", nLinked},
        {"localActiveTotal", nOv + nDev + nLog},
        {"routersInstalled", installedRouters},
        {"routersExpected", expected.size()},
        {"missingRouters", missingRouters.join(", ")},
        {"updateState", updateState},
        {"remoteHead", updateInfo.value("remote_head", "").toString()},
        {"localRepoHead", updateInfo.value("local_repo_head", "").toString()},
        {"updateError", updateInfo.value("error", "").toString()},
    };
    emit statusChanged();
}

void Backend::refreshAll() {
    loadPacksFromRegistry();
    openActivePackDatabases();
    loadUpstreamCategories();
    reloadUpstreamList();
    reloadLocalList();
    computeStatus(m_cachedUpdateInfo);
}

void Backend::runVerifyHash() {
    computeStatus(m_cachedUpdateInfo);
    const QString sha = m_packStatus.value("upstreamSha256").toString();
    const bool upOk = m_packStatus.value("upstreamIntegrityOk").toBool();
    const bool locOk = m_packStatus.value("localIntegrityOk").toBool();
    appendLog(QStringLiteral("[%1] Verified upstream.db: sha256=%2 quick_check=%3 | local.db quick_check=%4")
                  .arg(utcNow(), sha.isEmpty() ? "missing" : sha, upOk ? "ok" : "FAIL", locOk ? "ok" : "FAIL"));
    setNotice(upOk && locOk ? QStringLiteral("Integrity and SHA-256 verified") : QStringLiteral("Database integrity check failed"));
}

void Backend::startProcess(const QString &action, const QString &program, const QStringList &args,
                           bool parseStatusJson, bool reloadUpstreamAfter, bool reloadLocalAfter) {
    if (m_busy)
        return;
    if (program.isEmpty() || !QFileInfo::exists(program)) {
        appendLog(QStringLiteral("Cannot run %1: CLI binary not configured or missing (%2).").arg(action, program));
        setNotice(QStringLiteral("Missing CLI for %1").arg(action));
        return;
    }

    m_busy = true;
    m_busyAction = action;
    m_procStdout.clear();
    m_procParseStatusJson = parseStatusJson;
    m_procReloadUpstream = reloadUpstreamAfter;
    m_procReloadLocal = reloadLocalAfter;
    m_procLocker = std::make_unique<QEventLoopLocker>();
    emit busyChanged();

    QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
    if (!m_activePack.upstreamDb.isEmpty())
        env.insert("TDOS_UPSTREAM_DB", m_activePack.upstreamDb);
    if (!m_activePack.localDb.isEmpty())
        env.insert("TDOS_LOCAL_DIR", QFileInfo(m_activePack.localDb).absolutePath());
    env.insert("OPINIONATED_REGISTRY_DB", m_registryPath);
    m_proc.setProcessEnvironment(env);

    appendLog(QStringLiteral("$ %1 %2").arg(QFileInfo(program).fileName(), args.join(' ')));
    m_proc.start(program, args);
}

void Backend::runDiscoverSave() {
    startProcess("Host discovery", m_activePack.cliPath, {"discover", "--save"}, false, false, true);
}

void Backend::runCheckUpdates() {
    startProcess("Check upstream updates", m_activePack.cliPath, {"status", "--check-upstream", "--json"}, true, false, false);
}

void Backend::runApplyUpdate(bool pullFirst) {
    QStringList args = {"update", "--apply"};
    if (pullFirst)
        args << "--pull";
    startProcess(pullFirst ? "Pull and rebuild upstream.db" : "Rebuild upstream.db",
                 m_activePack.cliPath, args, false, true, false);
}

void Backend::runReinstallRouters() {
    if (m_activePack.cliPath.isEmpty())
        return;
    const QString installer = QDir::cleanPath(QFileInfo(m_activePack.cliPath).absolutePath() + "/../../install.sh");
    if (!QFileInfo::exists(installer)) {
        appendLog(QStringLiteral("Installer not found at %1").arg(installer));
        setNotice(QStringLiteral("install.sh not found for this pack"));
        return;
    }
    startProcess("Install skill routers", "/bin/bash", {installer}, false, true, false);
}

void Backend::clearLog() {
    m_maintenanceLog.clear();
    emit maintenanceLogChanged();
}

void Backend::copyToClipboard(const QString &text) {
    if (auto *cb = QGuiApplication::clipboard()) {
        cb->setText(text);
        setNotice(QStringLiteral("Copied to clipboard"));
    }
}

void Backend::appendLog(const QString &line) {
    if (line.isEmpty())
        return;
    if (!m_maintenanceLog.isEmpty())
        m_maintenanceLog += '\n';
    m_maintenanceLog += line;
    if (m_maintenanceLog.size() > 32000)
        m_maintenanceLog = m_maintenanceLog.right(28000);
    emit maintenanceLogChanged();
}

void Backend::setNotice(const QString &msg) {
    m_notice = msg;
    emit noticeChanged();
}

QString Backend::slugify(const QString &text) const {
    static const QRegularExpression bad(QStringLiteral("[^a-z0-9]+"));
    QString s = text.toLower().replace(bad, "-");
    while (s.startsWith('-'))
        s.remove(0, 1);
    while (s.endsWith('-'))
        s.chop(1);
    return s;
}

QString Backend::utcNow() const {
    return QDateTime::currentDateTimeUtc().toString(Qt::ISODate);
}
