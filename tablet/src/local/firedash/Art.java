package local.firedash;

import android.graphics.*;

/**
 * The pictures for each app. To use your own, copy this file to tablet/private/Art.java and change it there.
 * The build uses that copy instead, and git ignores it.
 */
class Art {
    private static final int MINT = 0xff9fe0d0, SKY = 0xff9cc9ff, SAND = 0xffffd9a0, DARK = 0xff1f1e1d;

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private final Path path = new Path();

    Art(android.content.res.AssetManager assets) {
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeCap(Paint.Cap.ROUND);
        line.setStrokeJoin(Paint.Join.ROUND);
    }

    /** Antigravity: a planet with a ring. */
    void antigravity(Canvas c, float cx, float cy, float width) {
        float u = width / 100;
        fill.setColor(SKY);
        line.setColor(SAND);
        line.setStrokeWidth(7 * u);
        box.set(cx - 46 * u, cy - 14 * u, cx + 46 * u, cy + 14 * u);
        c.save();
        c.rotate(-22, cx, cy);
        c.drawArc(box, 180, 180, false, line);      // the far side of the ring goes behind the planet
        c.drawCircle(cx, cy, 29 * u, fill);
        c.drawArc(box, 0, 180, false, line);
        c.restore();
    }

    /** Claude Code: a terminal window. */
    void code(Canvas c, float cx, float cy, float width) {
        float u = width / 100, x = cx - width / 2, y = cy - 32 * u;
        fill.setColor(MINT);
        box.set(x, y, x + 100 * u, y + 64 * u);
        c.drawRoundRect(box, 9 * u, 9 * u, fill);
        fill.setColor(DARK);
        for (int i = 0; i < 3; i++) c.drawCircle(x + (10 + i * 9) * u, y + 9 * u, 2.6f * u, fill);
        line.setColor(DARK);
        line.setStrokeWidth(6 * u);
        path.rewind();
        path.moveTo(x + 20 * u, y + 27 * u);
        path.lineTo(x + 34 * u, y + 38 * u);
        path.lineTo(x + 20 * u, y + 49 * u);
        c.drawPath(path, line);
        c.drawLine(x + 46 * u, y + 49 * u, x + 68 * u, y + 49 * u, line);
    }
}
