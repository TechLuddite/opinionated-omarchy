#pragma once

#include <QEventLoopLocker>
#include <QObject>
#include <QProcess>
#include <QString>
#include <QVariantList>
#include <QVariantMap>
#include <memory>

class Backend : public QObject {
    Q_OBJECT

    // Multi-pack registry state
    Q_PROPERTY(QVariantList packs READ packs NOTIFY packsChanged)
    Q_PROPERTY(QString activePackId READ activePackId NOTIFY activePackChanged)
    Q_PROPERTY(QString activePackName READ activePackName NOTIFY activePackChanged)
    Q_PROPERTY(bool hasProblems READ hasProblems NOTIFY activePackChanged)
    Q_PROPERTY(bool hasSkills READ hasSkills NOTIFY activePackChanged)
    Q_PROPERTY(bool hasAssets READ hasAssets NOTIFY activePackChanged)

    // Upstream read-only browser state
    Q_PROPERTY(QString upstreamSection READ upstreamSection WRITE setUpstreamSection NOTIFY upstreamFilterChanged)
    Q_PROPERTY(QString upstreamSearch READ upstreamSearch WRITE setUpstreamSearch NOTIFY upstreamFilterChanged)
    Q_PROPERTY(QString upstreamCategory READ upstreamCategory WRITE setUpstreamCategory NOTIFY upstreamFilterChanged)
    Q_PROPERTY(QString upstreamStatusFilter READ upstreamStatusFilter WRITE setUpstreamStatusFilter NOTIFY upstreamFilterChanged)
    Q_PROPERTY(QVariantList upstreamCategories READ upstreamCategories NOTIFY activePackChanged)
    Q_PROPERTY(QVariantList upstreamItems READ upstreamItems NOTIFY upstreamListChanged)
    Q_PROPERTY(int upstreamTotalCount READ upstreamTotalCount NOTIFY upstreamListChanged)
    Q_PROPERTY(QString selectedUpstreamId READ selectedUpstreamId NOTIFY selectedUpstreamChanged)
    Q_PROPERTY(QVariantMap selectedUpstream READ selectedUpstream NOTIFY selectedUpstreamChanged)

    // Local read-write store state
    Q_PROPERTY(QString localKindFilter READ localKindFilter WRITE setLocalKindFilter NOTIFY localFilterChanged)
    Q_PROPERTY(QString localSearch READ localSearch WRITE setLocalSearch NOTIFY localFilterChanged)
    Q_PROPERTY(QVariantList localItems READ localItems NOTIFY localListChanged)
    Q_PROPERTY(QString selectedLocalId READ selectedLocalId NOTIFY selectedLocalChanged)
    Q_PROPERTY(QVariantMap selectedLocal READ selectedLocal NOTIFY selectedLocalChanged)

    // Maintenance, health, and async process state
    Q_PROPERTY(QVariantMap packStatus READ packStatus NOTIFY statusChanged)
    Q_PROPERTY(bool busy READ busy NOTIFY busyChanged)
    Q_PROPERTY(QString busyAction READ busyAction NOTIFY busyChanged)
    Q_PROPERTY(QString maintenanceLog READ maintenanceLog NOTIFY maintenanceLogChanged)
    Q_PROPERTY(QString notice READ notice NOTIFY noticeChanged)

public:
    explicit Backend(const QString &registryPath = {}, QObject *parent = nullptr);
    ~Backend() override;

    QVariantList packs() const { return m_packs; }
    QString activePackId() const { return m_activePackId; }
    QString activePackName() const { return m_activePackName; }
    bool hasProblems() const { return m_hasProblems; }
    bool hasSkills() const { return m_hasSkills; }
    bool hasAssets() const { return m_hasAssets; }

    QString upstreamSection() const { return m_upstreamSection; }
    void setUpstreamSection(const QString &section);
    QString upstreamSearch() const { return m_upstreamSearch; }
    void setUpstreamSearch(const QString &query);
    QString upstreamCategory() const { return m_upstreamCategory; }
    void setUpstreamCategory(const QString &category);
    QString upstreamStatusFilter() const { return m_upstreamStatusFilter; }
    void setUpstreamStatusFilter(const QString &status);
    QVariantList upstreamCategories() const { return m_upstreamCategories; }
    QVariantList upstreamItems() const { return m_upstreamItems; }
    int upstreamTotalCount() const { return m_upstreamTotalCount; }
    QString selectedUpstreamId() const { return m_selectedUpstreamId; }
    QVariantMap selectedUpstream() const { return m_selectedUpstream; }

    QString localKindFilter() const { return m_localKindFilter; }
    void setLocalKindFilter(const QString &kind);
    QString localSearch() const { return m_localSearch; }
    void setLocalSearch(const QString &query);
    QVariantList localItems() const { return m_localItems; }
    QString selectedLocalId() const { return m_selectedLocalId; }
    QVariantMap selectedLocal() const { return m_selectedLocal; }

    QVariantMap packStatus() const { return m_packStatus; }
    bool busy() const { return m_busy; }
    QString busyAction() const { return m_busyAction; }
    QString maintenanceLog() const { return m_maintenanceLog; }
    QString notice() const { return m_notice; }

    // Pack management
    Q_INVOKABLE void selectPack(const QString &packId);
    Q_INVOKABLE bool addPack(const QString &id, const QString &name, const QString &description,
                             const QString &upstreamDb, const QString &localDb, const QString &cliPath,
                             const QString &repoDir, const QString &upstreamRepo);
    Q_INVOKABLE bool removePack(const QString &packId);

    // Upstream selection and navigation
    Q_INVOKABLE void selectUpstream(const QString &itemId);
    Q_INVOKABLE bool openUpstreamBySlug(const QString &slug);
    Q_INVOKABLE QVariantMap draftFromUpstream(const QString &itemId, const QString &mode) const;

    // Local SQLite CRUD
    Q_INVOKABLE void selectLocal(const QString &entryId);
    Q_INVOKABLE QString saveLocalEntry(const QString &id, const QString &kind, const QString &title,
                                       const QString &summary, const QString &body, const QString &tags,
                                       const QString &supersedes, const QString &sourceSlug,
                                       const QString &relation);
    Q_INVOKABLE bool setLocalActive(const QString &entryId, bool active);
    Q_INVOKABLE bool deleteLocalEntry(const QString &entryId);

    // Maintenance and async commands
    Q_INVOKABLE void refreshAll();
    Q_INVOKABLE void runVerifyHash();
    Q_INVOKABLE void runDiscoverSave();
    Q_INVOKABLE void runCheckUpdates();
    Q_INVOKABLE void runApplyUpdate(bool pullFirst);
    Q_INVOKABLE void runReinstallRouters();
    Q_INVOKABLE void clearLog();
    Q_INVOKABLE void copyToClipboard(const QString &text);

signals:
    void packsChanged();
    void activePackChanged();
    void upstreamFilterChanged();
    void upstreamListChanged();
    void selectedUpstreamChanged();
    void localFilterChanged();
    void localListChanged();
    void selectedLocalChanged();
    void statusChanged();
    void busyChanged();
    void maintenanceLogChanged();
    void noticeChanged();

private:
    struct PackRecord {
        QString id;
        QString name;
        QString description;
        QString upstreamDb;
        QString localDb;
        QString cliPath;
        QString repoDir;
        QString upstreamRepo;
        QString expectedRouters;
    };

    void initRegistry();
    void seedDefaultPackIfEmpty();
    void loadPacksFromRegistry();
    void openActivePackDatabases();
    void closeActivePackDatabases();
    void ensureLocalSchema();
    void loadUpstreamCategories();
    void reloadUpstreamList();
    void loadSelectedUpstreamDetail();
    void reloadLocalList();
    void loadSelectedLocalDetail();
    void computeStatus(const QVariantMap &remoteUpdateOverride = {});
    QVariantList linkedLocalEntriesFor(const QString &slug) const;
    QString computeFileSha256(const QString &path) const;
    bool quickCheckDb(const QString &path) const;
    QString buildFtsExpr(const QString &raw, bool requireAll) const;
    QString slugify(const QString &text) const;
    QString utcNow() const;
    void appendLog(const QString &line);
    void setNotice(const QString &msg);
    void startProcess(const QString &action, const QString &program, const QStringList &args,
                      bool parseStatusJson = false, bool reloadUpstreamAfter = false,
                      bool reloadLocalAfter = false);

    QString m_registryPath;
    QString m_regConnName;
    QString m_upConnName;
    QString m_locConnName;

    QList<PackRecord> m_packRecords;
    QVariantList m_packs;
    QString m_activePackId;
    QString m_activePackName;
    PackRecord m_activePack;

    bool m_hasProblems = false;
    bool m_hasSkills = false;
    bool m_hasAssets = false;
    bool m_upstreamOpen = false;
    bool m_localOpen = false;

    QString m_upstreamSection = QStringLiteral("corpus");
    QString m_upstreamSearch;
    QString m_upstreamCategory;
    QString m_upstreamStatusFilter;
    QVariantList m_upstreamCategories;
    QVariantList m_upstreamItems;
    int m_upstreamTotalCount = 0;
    QString m_selectedUpstreamId;
    QVariantMap m_selectedUpstream;

    QString m_localKindFilter = QStringLiteral("all");
    QString m_localSearch;
    QVariantList m_localItems;
    QString m_selectedLocalId;
    QVariantMap m_selectedLocal;

    QVariantMap m_packStatus;
    QVariantMap m_cachedUpdateInfo;
    bool m_busy = false;
    QString m_busyAction;
    QString m_maintenanceLog;
    QString m_notice;

    QProcess m_proc;
    QByteArray m_procStdout;
    bool m_procParseStatusJson = false;
    bool m_procReloadUpstream = false;
    bool m_procReloadLocal = false;
    std::unique_ptr<QEventLoopLocker> m_procLocker;
};
