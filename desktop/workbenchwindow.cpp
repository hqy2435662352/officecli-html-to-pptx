#include "workbenchwindow.h"
#include "engine_config.h"
#include "slidecanvas.h"

#include <QAction>
#include <QCloseEvent>
#include <QComboBox>
#include <QCryptographicHash>
#include <QDesktopServices>
#include <QDir>
#include <QFileDialog>
#include <QInputDialog>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLabel>
#include <QListWidget>
#include <QLockFile>
#include <QMenuBar>
#include <QMessageBox>
#include <QPushButton>
#include <QSaveFile>
#include <QSignalBlocker>
#include <QSplitter>
#include <QStackedWidget>
#include <QStandardPaths>
#include <QStatusBar>
#include <QTimer>
#include <QToolBar>
#include <QUrl>
#include <QVBoxLayout>

WorkbenchWindow::WorkbenchWindow(QWidget *parent) : QMainWindow(parent) {
    resize(1160, 760);
    auto *file = menuBar()->addMenu(tr("文件"));
    auto *toolbar = addToolBar(tr("编辑"));
    toolbar->setMovable(false);
    open = file->addAction(tr("打开 HTML…"), QKeySequence::Open, this, &WorkbenchWindow::chooseDocument);
    save = file->addAction(tr("保存 HTML"), QKeySequence::Save, this, [this] { request("save"); });
    save->setObjectName("save");
    copyDraft = file->addAction(tr("另存草稿副本…"), this, [this] { chooseCopy(); });
    build = file->addAction(tr("导出 PPTX"), QKeySequence(Qt::CTRL | Qt::Key_E), this, [this] { request("export"); });
    build->setObjectName("export");
    file->addSeparator();
    file->addAction(tr("关闭窗口"), QKeySequence::Close, this, &QWidget::close);
    toolbar->addActions({open, save, build});
    toolbar->addSeparator();
    zoom = new QComboBox;
    zoom->setObjectName("zoom");
    zoom->setAccessibleName(tr("画布缩放"));
    zoom->addItem(tr("适合窗口"), 0.);
    zoom->addItem("50%", .5);
    zoom->addItem("100%", 1.);
    toolbar->addWidget(zoom);
    auto *results = menuBar()->addMenu(tr("导出结果"));
    results->addAction(tr("打开 PPTX"), this, [this] { openResult(artifact["target_pptx"].toString()); });
    results->addAction(tr("打开证据目录"), this, [this] { openResult(artifact["target_evidence"].toString()); });
    results->addAction(tr("查看本页对比图"), this, [this] {
        const auto name = QString("comparisons/slide-%1.png").arg(pages->currentRow() + 1, 3, 10, QChar('0'));
        openResult(QDir(artifact["target_evidence"].toString()).filePath(name));
    });
    results->addAction(tr("打开成品目录"), this, [this] {
        openResult(QFileInfo(artifact["target_pptx"].toString()).absolutePath());
    });
    resultMenu = results->menuAction();
    resultMenu->setObjectName("results");

    stack = new QStackedWidget;
    setCentralWidget(stack);
    auto *welcome = new QWidget;
    auto *layout = new QVBoxLayout(welcome);
    auto *choose = new QPushButton(tr("打开幻灯片 HTML…"));
    layout->addWidget(choose, 0, Qt::AlignCenter);
    connect(choose, &QPushButton::clicked, this, &WorkbenchWindow::chooseDocument);
    stack->addWidget(welcome);
    auto *editor = new QSplitter;
    pages = new QListWidget;
    pages->setAccessibleName(tr("幻灯片列表"));
    pages->setMinimumWidth(100);
    pages->setTextElideMode(Qt::ElideRight);
    canvas = new SlideCanvas;
    editor->addWidget(pages);
    editor->addWidget(canvas);
    editor->setSizes({200, 960});
    editor->setStretchFactor(1, 1);
    stack->addWidget(editor);
    pageInfo = new QLabel;
    statusBar()->addPermanentWidget(pageInfo);
    statusBar()->setSizeGripEnabled(false);
    connect(pages, &QListWidget::currentRowChanged, this, [this](int row) { showPage(row); });
    connect(zoom, &QComboBox::currentIndexChanged, this, [this] { canvas->setZoom(zoom->currentData().toDouble()); });
    connect(canvas, &SlideCanvas::moveRequested, this, [this](const QString &marker, QPointF delta) {
        request("move", {{"marker", marker}, {"dx", delta.x()}, {"dy", delta.y()}});
    });
    connect(canvas, &SlideCanvas::textRequested, this, [this](const QString &marker, const QString &value) {
        bool accepted = false;
        const auto text = QInputDialog::getText(this, tr("编辑文字"), tr("文字"), QLineEdit::Normal, value, &accepted);
        if (accepted && text != value)
            request("text", {{"marker", marker}, {"value", text}});
    });

    QString python = qEnvironmentVariable("OFFICECLI_DESKTOP_PYTHON", OFFICECLI_DEFAULT_PYTHON);
    if (!QDir::isAbsolutePath(python)) {
        const auto found = QStandardPaths::findExecutable(python);
        if (!found.isEmpty())
            python = found;
    }
    auto env = QProcessEnvironment::systemEnvironment();
    if (QDir::isAbsolutePath(python))
        env.insert("PATH", QFileInfo(python).absolutePath() + QDir::listSeparator() + env.value("PATH"));
    env.insert("PYTHONUTF8", "1");
    worker.setProcessEnvironment(env);
    worker.setProgram(python);
    worker.setArguments({"-m", "officecli_html_to_pptx.desktop_worker"});
    connect(&worker, &QProcess::readyReadStandardOutput, this, &WorkbenchWindow::receive);
    connect(&worker, &QProcess::readyReadStandardError, this, [this] {
        errors = (errors + worker.readAllStandardError()).right(4096);
    });
    connect(&worker, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart)
            failedWorker(worker.errorString());
    });
    connect(&worker, &QProcess::finished, this, [this] {
        errors += worker.readAllStandardError();
        failedWorker(QString::fromUtf8(errors).trimmed());
    });
    setWindowTitle(tr("OfficeCLI 幻灯片"));
    refreshActions();
}

WorkbenchWindow::~WorkbenchWindow() {
    disconnect(&worker, nullptr, this, nullptr);
    if (worker.state() != QProcess::NotRunning) {
        worker.closeWriteChannel();
        if (!worker.waitForFinished(1500)) {
            worker.kill();
            worker.waitForFinished();
        }
    }
}

void WorkbenchWindow::chooseDocument() {
    if (!pending.isEmpty())
        return;
    const auto path = QFileDialog::getOpenFileName(this, tr("打开幻灯片 HTML"),
        QFileInfo(document["source_path"].toString()).absolutePath(), tr("HTML 文件 (*.html *.htm);;所有文件 (*)"));
    if (!path.isEmpty())
        openDocument(path);
}

void WorkbenchWindow::openDocument(const QString &path) {
    if (path.isEmpty() || !pending.isEmpty())
        return;
    protectDraft([this, path] {
        const auto dataDir = QDir(QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation));
        const QString source = QFileInfo(path).canonicalFilePath();
        if (!source.isEmpty() && source != document["source_path"].toString()) {
            if (!dataDir.mkpath("locks")) {
                showMessage(tr("无法创建文档锁目录。%1").arg(dataDir.path()));
                return;
            }
            const auto key = QCryptographicHash::hash(source.toUtf8(), QCryptographicHash::Sha256).toHex();
            openingLock = std::make_unique<QLockFile>(dataDir.filePath("locks/" + QString::fromLatin1(key)));
            openingLock->setStaleLockTime(0);
            if (!openingLock->tryLock()) {
                openingLock.reset();
                showMessage(tr("无法锁定此文件。请检查它是否已在另一个 OfficeCLI 窗口打开。"));
                return;
            }
        }
        request("open", {{"path", QFileInfo(path).absoluteFilePath()}, {"recovery_root", dataDir.filePath("recovery")}});
    });
}

void WorkbenchWindow::chooseCopy(std::function<void()> next) {
    const auto current = QFileInfo(document["source_path"].toString());
    copyPath = QFileDialog::getSaveFileName(this, tr("另存草稿副本"),
        current.dir().filePath(current.completeBaseName() + tr("-草稿.html")), tr("HTML 文件 (*.html *.htm)"));
    if (copyPath.isEmpty())
        return;
    if (QFileInfo(copyPath).absoluteFilePath() == current.absoluteFilePath() ||
        (QFileInfo::exists(copyPath) && QFileInfo(copyPath).canonicalFilePath() == current.canonicalFilePath())) {
        showMessage(tr("请选择与当前源文件不同的位置。"));
        return;
    }
    afterWrite = std::move(next);
    request("copy");
}

void WorkbenchWindow::protectDraft(std::function<void()> next) {
    if (document["draft_sha256"] == document["source_sha256"]) {
        next();
        return;
    }
    QMessageBox box(QMessageBox::Question, tr("有未保存的修改"), tr("如何处理当前 HTML 的修改？"), QMessageBox::Cancel, this);
    const bool conflict = document["state"] == "CONFLICT";
    auto *write = box.addButton(conflict ? tr("另存草稿副本…") : tr("保存 HTML"), QMessageBox::AcceptRole);
    QPushButton *keep = nullptr;
    if (!conflict && document["recovery"].toObject()["available"].toBool())
        keep = box.addButton(tr("保留恢复草稿"), QMessageBox::ActionRole);
    box.setDefaultButton(QMessageBox::Cancel);
    box.exec();
    if (box.clickedButton() == write) {
        if (conflict)
            chooseCopy(std::move(next));
        else {
            afterWrite = std::move(next);
            request("save");
        }
    } else if (keep && box.clickedButton() == keep) {
        afterWrite = std::move(next);
        request("keep");
    }
}

void WorkbenchWindow::closeEvent(QCloseEvent *event) {
    if (closingApproved) {
        event->accept();
        return;
    }
    event->ignore();
    if (!pending.isEmpty()) {
        closeAfterExport = pending == "export";
        showMessage(closeAfterExport ? tr("正在导出，完成后将关闭窗口。") : tr("正在处理当前操作，请稍候。"));
        return;
    }
    protectDraft([this] {
        closingApproved = true;
        QTimer::singleShot(0, this, &QWidget::close);
    });
}

void WorkbenchWindow::request(const QString &action, QJsonObject args) {
    if (!pending.isEmpty())
        return;
    pending = action;
    args.insert("action", action);
    if (action != "open")
        for (const QString key : {"draft_revision", "draft_sha256", "source_sha256"})
            args.insert(key, document[key]);
    refreshActions();
    if (action == "export")
        showMessage(tr("正在检查已保存的 HTML 并生成 PPTX 和逐页对比图…"));
    if (worker.state() == QProcess::NotRunning) {
        errors.clear();
        worker.start();
    }
    worker.write(QJsonDocument(args).toJson(QJsonDocument::Compact) + '\n');
}

void WorkbenchWindow::failedWorker(const QString &reason) {
    pending.clear();
    afterWrite = {};
    closeAfterExport = false;
    openingLock.reset();
    documentLock.reset();
    document = {};
    artifact = {};
    stack->setCurrentIndex(0);
    pageInfo->clear();
    setWindowModified(false);
    setWindowTitle(tr("OfficeCLI 幻灯片"));
    refreshActions();
    showMessage(tr("引擎已停止。重新打开 HTML 可恢复已有草稿。%1").arg(reason));
}

void WorkbenchWindow::receive() {
    if (!worker.canReadLine())
        return;
    QJsonParseError parse;
    const auto response = QJsonDocument::fromJson(worker.readLine(), &parse).object();
    if (parse.error != QJsonParseError::NoError || !response.contains("ok")) {
        worker.kill();
        return;
    }
    const QString action = pending;
    pending.clear();
    const bool success = response["ok"].toBool();
    const bool opened = success && action == "open";
    if (action == "open") {
        if (opened && openingLock)
            documentLock = std::move(openingLock);
        else
            openingLock.reset();
    }
    const auto selection = opened ? QString() : canvas->selectedMarker();
    int row = opened ? 0 : qMax(0, pages->currentRow());
    document = response["document"].toObject();
    const auto result = response["result"].toObject();
    if (opened || (!artifact.isEmpty() && artifact["sha"] != document["draft_sha256"]))
        artifact = {};
    if (success && action == "export") {
        artifact = result;
        artifact.insert("sha", document["source_sha256"]);
    }
    if (!document.isEmpty()) {
        stack->setCurrentIndex(1);
        const auto slides = document["slides"].toArray();
        const QSignalBlocker blocker(pages);
        pages->clear();
        for (const auto &slide : slides) {
            const auto objects = slide.toObject()["objects"].toArray();
            const auto label = objects.isEmpty() ? QString() : objects.first().toObject()["text"].toString().simplified();
            pages->addItem(tr("%1　%2").arg(pages->count() + 1).arg(label));
        }
        row = qMin(row, pages->count() - 1);
        pages->setCurrentRow(row);
        showPage(row, selection);
        setWindowTitle(QFileInfo(document["source_path"].toString()).fileName() + tr("[*] — OfficeCLI 幻灯片"));
        setWindowModified(document["draft_sha256"] != document["source_sha256"]);
    }
    refreshActions();
    auto next = std::move(afterWrite);
    afterWrite = {};
    if (!success) {
        closeAfterExport = false;
        showMessage(response["error"].toString());
        return;
    }
    if (opened) {
        showMessage(tr("拖动标题调整位置，双击或按 F2 修改文字。"));
        if (document["recovery"].toObject()["available"].toBool() &&
            QMessageBox::question(this, tr("恢复草稿"), tr("发现基于当前文件的未保存草稿，要恢复吗？")) == QMessageBox::Yes)
            request("restore");
    } else if (action == "copy") {
        QSaveFile file(copyPath);
        const auto bytes = result["text"].toString().toUtf8();
        if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) {
            showMessage(tr("副本保存失败。%1").arg(file.errorString()));
            return;
        }
        showMessage(tr("已保存草稿副本到 %1").arg(copyPath));
    } else if (action == "export") {
        showMessage(tr("已生成 %1。可从“导出结果”打开成品、证据和对比图。").arg(artifact["target_pptx"].toString()));
        if (closeAfterExport)
            close();
    } else {
        showMessage(action == "save" ? tr("已保存 HTML。") : tr("草稿已更新，保存 HTML 后可导出。"));
    }
    if (next)
        next();
}

void WorkbenchWindow::showPage(int index, const QString &selection) {
    const auto slides = document["slides"].toArray();
    const auto slide = slides.at(index).toObject();
    canvas->showSlide(slide, selection);
    if (index < 0) {
        pageInfo->setText(tr("未找到 .slide 页面"));
        return;
    }
    auto label = tr("第 %1 / %2 页").arg(index + 1).arg(slides.size());
    if (slide.contains("reason"))
        label += tr(" · 此页布局暂不支持原生预览");
    else if (const int omitted = slide["omitted"].toInt(); omitted > 0)
        label += tr(" · 画布未显示 %1 个对象").arg(omitted);
    pageInfo->setText(label);
    pageInfo->setToolTip(slide["reason"].toString());
}

void WorkbenchWindow::refreshActions() {
    const bool ready = pending.isEmpty();
    const bool loaded = ready && !document.isEmpty();
    const bool dirty = document["source_sha256"] != document["draft_sha256"];
    open->setEnabled(ready);
    save->setEnabled(loaded && dirty);
    copyDraft->setEnabled(loaded);
    build->setEnabled(loaded && !dirty && document["state"] != "CONFLICT");
    zoom->setEnabled(loaded);
    canvas->setEnabled(loaded);
    resultMenu->setEnabled(loaded && !artifact.isEmpty());
}

void WorkbenchWindow::openResult(const QString &path) {
    if (!QFileInfo::exists(path) || !QDesktopServices::openUrl(QUrl::fromLocalFile(path)))
        showMessage(tr("无法使用系统关联程序打开文件。位置为 %1").arg(path));
}

void WorkbenchWindow::showMessage(const QString &text) {
    statusBar()->showMessage(text);
    statusBar()->setToolTip(text);
}
