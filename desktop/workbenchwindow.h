#pragma once

#include <QJsonObject>
#include <QMainWindow>
#include <QProcess>
#include <functional>
#include <memory>

class QAction;
class QComboBox;
class QLabel;
class QLockFile;
class QListWidget;
class QStackedWidget;
class SlideCanvas;

class WorkbenchWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit WorkbenchWindow(QWidget *parent = nullptr);
    ~WorkbenchWindow() override;
    void openDocument(const QString &path);

protected:
    void closeEvent(QCloseEvent *event) override;

private:
    void request(const QString &action, QJsonObject args = {});
    void receive();
    void failedWorker(const QString &reason);
    void refreshActions();
    void showPage(int index, const QString &selection = {});
    void chooseDocument();
    void chooseCopy(std::function<void()> next = {});
    void protectDraft(std::function<void()> next);
    void openResult(const QString &path);
    void showMessage(const QString &text);

    QProcess worker;
    QByteArray errors;
    QString pending, copyPath;
    QJsonObject document, artifact;
    std::function<void()> afterWrite;
    std::unique_ptr<QLockFile> documentLock, openingLock;
    bool closingApproved = false, closeAfterExport = false;
    SlideCanvas *canvas;
    QListWidget *pages;
    QComboBox *zoom;
    QStackedWidget *stack;
    QLabel *pageInfo;
    QAction *open, *save, *copyDraft, *build, *resultMenu;
};
