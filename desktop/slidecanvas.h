#pragma once

#include <QGraphicsView>
#include <QJsonObject>

class SlideCanvas : public QGraphicsView {
    Q_OBJECT
public:
    explicit SlideCanvas(QWidget *parent = nullptr);
    void showSlide(const QJsonObject &slide, const QString &selected = {});
    void setZoom(qreal factor);
    QString selectedMarker() const;

signals:
    void moveRequested(const QString &marker, QPointF delta);
    void textRequested(const QString &marker, const QString &text);

protected:
    void resizeEvent(QResizeEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void mouseDoubleClickEvent(QMouseEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;

private:
    void editSelection();
    QGraphicsItem *dragged = nullptr;
    QPointF dragStart, sourcePosition;
    qreal zoom = 0;
};
