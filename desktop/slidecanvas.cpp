#include "slidecanvas.h"

#include <QGraphicsRectItem>
#include <QGraphicsScene>
#include <QJsonArray>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QPainter>
#include <QScrollBar>
#include <QStyleOptionGraphicsItem>
#include <QTextOption>

namespace {
class TitleItem final : public QGraphicsRectItem {
public:
    explicit TitleItem(const QJsonObject &object)
        : QGraphicsRectItem(0, 0, object["width"].toDouble(), object["height"].toDouble()),
          title(object["text"].toString()) {
        setPen(Qt::NoPen);
        setPos(object["left"].toDouble(), object["top"].toDouble());
        setTransformOriginPoint(rect().center());
        setRotation(object["angle"].toDouble());
        setFlag(ItemIsSelectable);
        setCursor(Qt::OpenHandCursor);
        setData(0, object["marker"].toString());
        setData(1, title);
        const auto style = object["style"].toObject();
        QStringList families = style["font-family"].toString().split(',', Qt::SkipEmptyParts);
        for (auto &family : families)
            family = family.trimmed().remove('"').remove('\'');
        if (!families.isEmpty())
            font.setFamilies(families);
        const QString tag = object["tag"].toString();
        const QString size = style["font-size"].toString();
        bool validSize = false;
        const qreal pixels = size.chopped(2).toDouble(&validSize);
        font.setPixelSize(size.endsWith("px") && validSize && pixels > 0 && pixels < 10000
                          ? qMax(1, qRound(pixels)) : (tag == "h1" ? 32 : tag == "h2" ? 24 : 16));
        const QString weight = style["font-weight"].toString();
        bool numeric = false;
        const int w = weight.toInt(&numeric);
        if (numeric)
            font.setWeight(QFont::Weight(qBound(1, w, 1000)));
        else
            font.setBold(weight == "bold" || (weight.isEmpty() && tag.startsWith('h')));
        font.setItalic(style["font-style"].toString() == "italic");
        color = QColor(style["color"].toString());
        if (!color.isValid())
            color = Qt::black;
        const auto align = style["text-align"].toString();
        layout.setAlignment(align == "center" ? Qt::AlignHCenter : align == "right" ? Qt::AlignRight : Qt::AlignLeft);
        layout.setWrapMode(QTextOption::WrapAtWordBoundaryOrAnywhere);
    }

    void paint(QPainter *painter, const QStyleOptionGraphicsItem *, QWidget *) override {
        painter->save();
        painter->setClipRect(rect());
        painter->setFont(font);
        painter->setPen(color);
        painter->drawText(rect(), title.simplified(), layout);
        if (isSelected()) {
            QPen outline(QColor("#19748a"), 2, Qt::DashLine);
            outline.setCosmetic(true);
            painter->setPen(outline);
            painter->setBrush(Qt::NoBrush);
            painter->drawRect(rect());
        }
        painter->restore();
    }

private:
    QString title;
    QFont font;
    QColor color;
    QTextOption layout;
};
}

SlideCanvas::SlideCanvas(QWidget *parent) : QGraphicsView(parent) {
    setScene(new QGraphicsScene(this));
    setBackgroundBrush(QColor("#dce1e3"));
    setRenderHints(QPainter::Antialiasing | QPainter::TextAntialiasing);
    setAccessibleName(tr("幻灯片画布"));
    setFocusPolicy(Qt::StrongFocus);
    setFrameShape(QFrame::NoFrame);
}

QString SlideCanvas::selectedMarker() const {
    const auto selected = scene()->selectedItems();
    return selected.isEmpty() ? QString() : selected.first()->data(0).toString();
}

void SlideCanvas::showSlide(const QJsonObject &slide, const QString &selected) {
    dragged = nullptr;
    scene()->clear();
    const QRectF page(0, 0, slide["width"].toDouble(), slide["height"].toDouble());
    if (page.isEmpty()) {
        scene()->setSceneRect(0, 0, 1, 1);
        return;
    }
    QColor background(slide["background"].toString());
    auto *paper = scene()->addRect(page, Qt::NoPen, background.isValid() ? background : Qt::white);
    paper->setZValue(-1);
    paper->setAcceptedMouseButtons(Qt::NoButton);
    for (const auto &object : slide["objects"].toArray()) {
        auto *item = new TitleItem(object.toObject());
        scene()->addItem(item);
        if (item->data(0).toString() == selected)
            item->setSelected(true);
    }
    scene()->setSceneRect(page.adjusted(-24, -24, 24, 24));
    if (zoom == 0)
        setZoom(0);
}

void SlideCanvas::setZoom(qreal factor) {
    zoom = factor;
    // Permanent scrollbar policies in fit mode avoid fitInView/resize recursion.
    const auto policy = zoom > 0 ? Qt::ScrollBarAsNeeded : Qt::ScrollBarAlwaysOff;
    setHorizontalScrollBarPolicy(policy);
    setVerticalScrollBarPolicy(policy);
    if (zoom == 0)
        fitInView(scene()->sceneRect(), Qt::KeepAspectRatio);
    else
        setTransform(QTransform::fromScale(zoom, zoom));
}

void SlideCanvas::resizeEvent(QResizeEvent *event) {
    QGraphicsView::resizeEvent(event);
    if (zoom == 0)
        fitInView(scene()->sceneRect(), Qt::KeepAspectRatio);
}

void SlideCanvas::mousePressEvent(QMouseEvent *event) {
    if (event->button() == Qt::LeftButton) {
        auto *item = itemAt(event->position().toPoint());
        scene()->clearSelection();
        if (item && item->flags().testFlag(QGraphicsItem::ItemIsSelectable)) {
            dragged = item;
            dragged->setSelected(true);
            dragStart = mapToScene(event->position().toPoint());
            sourcePosition = dragged->pos();
            event->accept();
            return;
        }
    }
    QGraphicsView::mousePressEvent(event);
}

void SlideCanvas::mouseMoveEvent(QMouseEvent *event) {
    if (dragged) {
        dragged->setPos(sourcePosition + mapToScene(event->position().toPoint()) - dragStart);
        event->accept();
        return;
    }
    QGraphicsView::mouseMoveEvent(event);
}

void SlideCanvas::mouseReleaseEvent(QMouseEvent *event) {
    if (dragged && event->button() == Qt::LeftButton) {
        const QPointF delta = mapToScene(event->position().toPoint()) - dragStart;
        const QString marker = dragged->data(0).toString();
        dragged->setPos(sourcePosition);
        dragged = nullptr;
        if (!delta.isNull())
            emit moveRequested(marker, delta);
        event->accept();
        return;
    }
    QGraphicsView::mouseReleaseEvent(event);
}

void SlideCanvas::editSelection() {
    const auto selected = scene()->selectedItems();
    if (!selected.isEmpty())
        emit textRequested(selected.first()->data(0).toString(), selected.first()->data(1).toString());
}

void SlideCanvas::mouseDoubleClickEvent(QMouseEvent *event) {
    if (event->button() == Qt::LeftButton) {
        auto *item = itemAt(event->position().toPoint());
        if (item && item->flags().testFlag(QGraphicsItem::ItemIsSelectable)) {
            dragged = nullptr;
            item->setSelected(true);
            editSelection();
            event->accept();
            return;
        }
    }
    QGraphicsView::mouseDoubleClickEvent(event);
}

void SlideCanvas::keyPressEvent(QKeyEvent *event) {
    if (event->key() == Qt::Key_F2) {
        editSelection();
        return;
    }
    const int step = event->modifiers().testFlag(Qt::ShiftModifier) ? 10 : 1;
    QPointF delta;
    switch (event->key()) {
    case Qt::Key_Left: delta.setX(-step); break;
    case Qt::Key_Right: delta.setX(step); break;
    case Qt::Key_Up: delta.setY(-step); break;
    case Qt::Key_Down: delta.setY(step); break;
    default: QGraphicsView::keyPressEvent(event); return;
    }
    if (!selectedMarker().isEmpty())
        emit moveRequested(selectedMarker(), delta);
    else
        QGraphicsView::keyPressEvent(event);
}
