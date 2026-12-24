package local.firedash;

import android.graphics.*;

/**
 * The pictures on alert screens. To use your own, copy this file to tablet/private/Art.java and change it there.
 * The build uses that copy instead, and git ignores it.
 */
class Art {
    static final int DESKTOP_BACKGROUND = 0xff4a4391, DESKTOP_TEXT = 0xfff4f2ff;
    private static final int PAPER = 0xfff4f2ff, MINT = 0xff9fe0d0, DARK = 0xff1f1e1d;

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private final Path path = new Path();

    Art() {
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeCap(Paint.Cap.ROUND);
        line.setStrokeJoin(Paint.Join.ROUND);
    }

    /** Claude Desktop: a speech bubble. */
    void desktop(Canvas c, float cx, float cy, float size) {
        float u = size / 100, x = cx - size / 2, y = cy - size / 2;
        fill.setColor(PAPER);
        box.set(x + 4 * u, y + 12 * u, x + 96 * u, y + 76 * u);
        c.drawRoundRect(box, 16 * u, 16 * u, fill);
        path.rewind();
        path.moveTo(x + 22 * u, y + 70 * u);
        path.lineTo(x + 22 * u, y + 94 * u);
        path.lineTo(x + 48 * u, y + 74 * u);
        path.close();
        c.drawPath(path, fill);
        line.setColor(DESKTOP_BACKGROUND);
        line.setStrokeWidth(6 * u);
        c.drawLine(x + 22 * u, y + 34 * u, x + 78 * u, y + 34 * u, line);
        c.drawLine(x + 22 * u, y + 50 * u, x + 58 * u, y + 50 * u, line);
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
