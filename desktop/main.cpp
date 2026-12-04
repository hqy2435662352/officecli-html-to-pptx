#include "workbenchwindow.h"
#include <QApplication>
#include <QCommandLineParser>
#include <QIcon>

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    app.setApplicationName("officecli-slides");
    app.setWindowIcon(QIcon::fromTheme("x-office-presentation"));
    app.setApplicationDisplayName(QObject::tr("OfficeCLI 幻灯片"));
    QCommandLineParser args;
    args.setApplicationDescription(QObject::tr("编辑本地幻灯片 HTML 并导出 PPTX"));
    args.addHelpOption();
    args.addPositionalArgument("html", QObject::tr("要打开的幻灯片 HTML 文件"), "[html]");
    args.process(app);
    WorkbenchWindow window;
    window.show();
    if (!args.positionalArguments().isEmpty())
        window.openDocument(args.positionalArguments().first());
    return app.exec();
}
