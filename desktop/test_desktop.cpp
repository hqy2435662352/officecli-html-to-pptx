#include "slidecanvas.h"
#include "workbenchwindow.h"

#include <QAction>
#include <QComboBox>
#include <QDir>
#include <QFile>
#include <QGraphicsItem>
#include <QInputDialog>
#include <QMessageBox>
#include <QPushButton>
#include <QTimer>
#include <QSignalSpy>
#include <QStandardPaths>
#include <QStatusBar>
#include <QTemporaryDir>
#include <QTest>

namespace {
QByteArray readFile(const QString &path) {
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

QGraphicsItem *findTitle(SlideCanvas *view, const QString &text) {
    for (auto *item : view->scene()->items())
        if (item->data(1).toString() == text)
            return item;
    return nullptr;
}
}

class DesktopTest : public QObject {
    Q_OBJECT
private slots:
    void initTestCase() { QStandardPaths::setTestModeEnabled(true); }

    void unsavedTextAndExternalConflict() {
        QTemporaryDir temp;
        const auto path = QDir(temp.path()).filePath("复核.html");
        QVERIFY(QFile::copy(TEST_DECK, path));
        WorkbenchWindow editor;
        editor.show();
        editor.openDocument(path);
        auto *view = editor.findChild<SlideCanvas *>();
        auto *save = editor.findChild<QAction *>("save");
        const QString first = "包装线交付复核";
        QTRY_VERIFY_WITH_TIMEOUT(findTitle(view, first), 10000);

        WorkbenchWindow other;
        other.openDocument(path);
        QVERIFY(other.statusBar()->currentMessage().contains("另一个"));
        const QByteArray original = readFile(path);
        QTimer::singleShot(0, this, [] {
            auto *dialog = qobject_cast<QInputDialog *>(QApplication::activeModalWidget());
            QVERIFY(dialog);
            dialog->setTextValue("已完成交付复核");
            dialog->accept();
        });
        const QPoint click = view->mapFromScene(QPointF(200, 220));
        QTest::mouseDClick(view->viewport(), Qt::LeftButton, Qt::NoModifier, click);
        QTRY_VERIFY_WITH_TIMEOUT(save->isEnabled(), 5000);
        QVERIFY(findTitle(view, "已完成交付复核"));
        QCOMPARE(readFile(path), original);

        QTimer::singleShot(0, this, [] {
            auto *box = qobject_cast<QMessageBox *>(QApplication::activeModalWidget());
            QVERIFY(box);
            box->button(QMessageBox::Cancel)->click();
        });
        editor.close();
        QVERIFY(editor.isVisible());
        QVERIFY(editor.isWindowModified());

        QFile external(path);
        QVERIFY(external.open(QIODevice::Append));
        QVERIFY(external.write("<!-- external -->") > 0);
        external.close();
        save->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(editor.statusBar()->currentMessage().contains("磁盘上的 HTML"), 5000);
        QVERIFY(editor.isWindowModified());
        QCOMPARE(readFile(path), original + "<!-- external -->");
    }

    void dragSaveReopen_data() {
        QTest::addColumn<int>("percent");
        QTest::newRow("50-percent") << 50;
        QTest::newRow("100-percent") << 100;
    }

    void dragSaveReopen() {
        QFETCH(int, percent);
        QTemporaryDir temp;
        QVERIFY(temp.isValid());
        const QString evidenceRoot = qEnvironmentVariable("OFFICECLI_DESKTOP_E2E_DIR");
        const QDir run(evidenceRoot.isEmpty() ? temp.path() : evidenceRoot);
        const QString subdir = QString::number(percent);
        QVERIFY(run.mkdir(subdir));
        const auto root = QDir(run.filePath(subdir));
        const auto deck = root.filePath("titles.html");
        QVERIFY(QFile::copy(TEST_DECK, deck));
        const auto original = readFile(deck);
        WorkbenchWindow window;
        window.show();
        QVERIFY(QTest::qWaitForWindowExposed(&window));
        window.openDocument(deck);
        auto *view = window.findChild<SlideCanvas *>();
        auto *zoom = window.findChild<QComboBox *>("zoom");
        auto *save = window.findChild<QAction *>("save");
        auto *build = window.findChild<QAction *>("export");
        const QString first = "包装线交付复核", second = "本周完成包装箱抽检";
        QTRY_VERIFY_WITH_TIMEOUT(findTitle(view, first) && findTitle(view, second), 10000);
        QCOMPARE(findTitle(view, first)->pos(), QPointF(160, 180));
        QCOMPARE(findTitle(view, second)->pos(), QPointF(160, 440));
        zoom->setCurrentText(QString::number(percent) + "%");
        QCOMPARE(view->transform().m11(), percent / 100.);
        const QPointF anchor(210, 220);
        view->centerOn(anchor);
        const auto start = view->mapFromScene(anchor);
        const QPoint screenDelta(120 * percent / 100, 68 * percent / 100);
        QVERIFY(view->viewport()->rect().contains(start + screenDelta));
        QCOMPARE(view->itemAt(start), findTitle(view, first));
        QSignalSpy moves(view, &SlideCanvas::moveRequested);
        QTest::mousePress(view->viewport(), Qt::LeftButton, Qt::NoModifier, start);
        QTest::mouseMove(view->viewport(), start + screenDelta);
        QCOMPARE(findTitle(view, first)->pos(), QPointF(280, 248));
        QTest::mouseRelease(view->viewport(), Qt::LeftButton, Qt::NoModifier, start + screenDelta);
        QCOMPARE(moves.size(), 1);
        QCOMPARE(moves.first().at(1).toPointF(), QPointF(120, 68));
        QTRY_VERIFY_WITH_TIMEOUT(save->isEnabled(), 10000);
        QVERIFY(window.isWindowModified());
        QVERIFY(!build->isEnabled());
        QCOMPARE(readFile(deck), original);
        save->trigger();
        QTRY_VERIFY_WITH_TIMEOUT(build->isEnabled(), 10000);
        QByteArray expected = original;
        expected.replace("id=\"review\">", "id=\"review\" style=\"left: 280px; top: 248px\">");
        QCOMPARE(readFile(deck), expected);
        window.openDocument(deck);
        QTRY_VERIFY_WITH_TIMEOUT(build->isEnabled(), 10000);
        QCOMPARE(findTitle(view, first)->pos(), QPointF(280, 248));
        QCOMPARE(findTitle(view, second)->pos(), QPointF(160, 440));
        if (!evidenceRoot.isEmpty()) {
            zoom->setCurrentIndex(0);
            QVERIFY(window.grab().save(root.filePath("native-window.png")));
            build->trigger();
            auto *results = window.findChild<QAction *>("results");
            QTRY_VERIFY_WITH_TIMEOUT(build->isEnabled(), 180000);
            QVERIFY2(results->isEnabled(), qPrintable(window.statusBar()->currentMessage()));
            QVERIFY(QFileInfo::exists(root.filePath(".officecli-workbench/titles-r01.pptx")));
        }
    }
};

QTEST_MAIN(DesktopTest)
#include "test_desktop.moc"
