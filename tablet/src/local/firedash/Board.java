package local.firedash;

import android.graphics.*;
import android.os.SystemClock;
import android.text.*;
import android.view.*;
import java.text.SimpleDateFormat;
import java.util.*;
import org.json.*;

/** Draws the whole dashboard. Sizes are real pixels on the 1280 x 800 screen. */
class Board extends View {
    static final int HOLD = 900, SETTLE = 700, LONG = 1200;
    static final int L = 60, R = 1220;

    private final Main main;
    private final Typeface regular, medium, semi, heavy, mono;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG), line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint t = new TextPaint(Paint.ANTI_ALIAS_FLAG | Paint.SUBPIXEL_TEXT_FLAG);
    private final Path tick = new Path();
    private final Art art;
    private final RectF box = new RectF();
    private final Rect spin = new Rect();
    private final SimpleDateFormat clock = new SimpleDateFormat("HH:mm", Locale.UK), date = new SimpleDateFormat("EEEE d MMMM", Locale.UK);

    private JSONObject state = new JSONObject(), stats;
    private JSONArray sessions = new JSONArray(), asks = sessions, alerts = sessions;
    private boolean online, awake = true;
    private int columns = 4;
    private String lastMinute = "", shown = "";
    private long stateAt;                       // when the last state arrived
    private long shownAt;                       // when the current request appeared
    private boolean fits;                       // the whole command is on screen

    private final RectF deny = new RectF(20, 590, 0, 0), approve = new RectF();
    private String held;                        // the request being held
    private long heldAt;
    private float downX, downY;
    private boolean canApprove, canDeny, down, homePress;

    Board(Main m) {
        super(m);
        main = m;
        art = new Art(m.getAssets());
        AssetManagerFonts f = new AssetManagerFonts(m);
        regular = f.get("RedHatDisplay-Regular"); medium = f.get("RedHatDisplay-Medium");
        semi = f.get("RedHatDisplay-SemiBold"); heavy = f.get("RedHatDisplay-ExtraBold"); mono = f.get("JetBrainsMono-Regular");
        line.setStyle(Paint.Style.STROKE); line.setStrokeCap(Paint.Cap.ROUND); line.setStrokeJoin(Paint.Join.ROUND);
        deny.set(L, 590, 440, 718); approve.set(464, 590, R, 718);
        setFilterTouchesWhenObscured(true);
    }

    static class AssetManagerFonts {
        final android.content.Context c;
        AssetManagerFonts(android.content.Context c) { this.c = c; }
        Typeface get(String n) { return Typeface.createFromAsset(c.getAssets(), n + ".otf"); }
    }

    // --- data ---
    void message(JSONObject m) {
        switch (m.optString("t")) {
            case "state":
                state = m; stateAt = SystemClock.uptimeMillis(); sessions = list("sessions"); asks = list("asks"); alerts = list("alerts");
                String now = key();
                if (!now.equals(shown)) { shown = now; shownAt = SystemClock.uptimeMillis(); held = null; main.dim(); }
                break;
            case "stats": stats = m; break;
            case "setup": main.flip(m.optBoolean("flip")); return;
            default: return;
        }
        if (awake) invalidate();
    }
    private JSONArray list(String k) { JSONArray a = state.optJSONArray(k); return a == null ? new JSONArray() : a; }
    /** Alerts show over a request that can only be answered on the PC, but never over one with buttons. */
    private boolean alertOnTop() {
        if (alerts.length() == 0) return false;
        if (asks.length() == 0) return true;
        JSONObject a = ask();
        boolean buttons = !antigravity(a) && !a.optString("text").isEmpty() && state.optBoolean("can");
        return !buttons && !alert().optString("k").equals("needs");
    }
    private String key() { return alertOnTop() ? "n" + alert().optString("id") : asks.length() > 0 ? "a" + ask().optString("id") : ""; }
    private JSONObject ask() { return asks.optJSONObject(0); }
    private JSONObject alert() { return alerts.optJSONObject(alerts.length() - 1); }
    boolean calm() { return key().isEmpty(); }

    void connected(boolean on) {
        online = on;
        if (!on) { state = new JSONObject(); sessions = asks = alerts = new JSONArray(); stats = null; held = null; shown = ""; }
        invalidate();
    }
    void awake(boolean on) { awake = on; held = null; if (on) invalidate(); }
    void tick() {
        if (!awake) return;
        String m = clock.format(new Date());
        if (!m.equals(lastMinute)) invalidate();
        else if (!spin.isEmpty()) invalidate();
    }

    // --- drawing ---
    private void style(Typeface f, float size, int colour) { t.setTypeface(f); t.setTextSize(size); t.setColor(colour); t.setLetterSpacing(0); t.setTextAlign(Paint.Align.LEFT); t.setFontFeatureSettings("tnum"); }
    private void text(Canvas c, String s, float x, float y) { c.drawText(s, x, y, t); }
    private void right(Canvas c, String s, float x, float y) { t.setTextAlign(Paint.Align.RIGHT); c.drawText(s, x, y, t); t.setTextAlign(Paint.Align.LEFT); }
    private String cut(String s, float w) { return TextUtils.ellipsize(s, t, w, TextUtils.TruncateAt.END).toString(); }

    @Override protected void onDraw(Canvas c) {
        lastMinute = clock.format(new Date());
        spin.setEmpty();
        canApprove = canDeny = false;
        if (!online) home(c, 0xff2b3638, 0xffe9eeee, 0xffa3b1b3, 0xff3d4a4d, 0xffc3cfd0);
        else if (alertOnTop()) alert(c, alert());
        else if (asks.length() > 0) ask(c, ask());
        else home(c, 0xff0f4a4d, 0xfff1fbf8, 0xffa9d3cf, 0xff1f6165, 0xffd5f0ea);
    }

    private static boolean antigravity(JSONObject o) { return o.optString("a").equals("antigravity"); }

    private void home(Canvas c, int bg, int fg, int dim, int track, int bar) {
        c.drawColor(bg);
        style(medium, 196, fg); t.setLetterSpacing(-0.046f); text(c, lastMinute, L - 8, 372);
        style(regular, 36, dim); text(c, date.format(new Date()), L, 434);
        if (!online) { style(regular, 30, dim); text(c, "PC not connected", L, 486); }
        else if (state.optBoolean("quiet")) { style(regular, 30, dim); text(c, "Quiet: alerts won't wake the screen", L, 486); }

        int n = Math.min(sessions.length(), 5), pitch = 104, x = 600;
        float y = 330 - n * pitch / 2f;
        if (n == 0 && online) { style(regular, 32, dim); text(c, "No coding sessions found", x, 340); }
        for (int i = 0; i < n; i++, y += pitch) {
            JSONObject s = sessions.optJSONObject(i);
            String st = s.optString("s");
            int col = st.equals("idle") ? dim : fg;
            icon(c, st, x, y + 18, 40, col);
            String note = s.optString("x"), word = !note.isEmpty() ? note : st.equals("waiting") ? "Needs you" : st.equals("working") ? "Working" : st.equals("done") ? "Finished" : st.equals("error") ? "Error" : "Idle";
            style(medium, 28, col); right(c, word, R, y + 34);
            float used = t.measureText(word) + 24;
            style(regular, 24, dim); right(c, ago(s.optLong("at"), st), R, y + 68);
            style(semi, 36, col);
            String name = cut(s.optString("p"), R - x - 66 - used - 54);
            text(c, name, x + 66, y + 36);
            float mx = x + 66 + t.measureText(name) + 35;
            if (antigravity(s)) art.antigravity(c, mx, y + 23, 34); else art.code(c, mx, y + 23, 38);
            style(regular, 26, dim); text(c, cut(s.optString("n"), R - x - 66 - 190), x + 66, y + 70);
        }
        if (sessions.length() > n) { style(regular, 24, dim); text(c, (sessions.length() - n) + " more", x + 66, y + 14); }
        if (stats != null) {
            boolean gpu = stats.optBoolean("hasgpu");
            columns = gpu ? 4 : 2;
            JSONArray g = stats.optJSONArray("gpu");
            double mem = stats.optDouble("mem"), memt = stats.optDouble("memt", 1);
            stat(c, 0, "CPU", stats.optInt("cpu") + "%", stats.isNull("temp") ? "" : stats.optInt("temp") + "°", stats.optInt("cpu") / 100f, fg, dim, track, bar);
            stat(c, 1, "Memory", mem + " GB", "of " + (int) memt, (float) (mem / memt), fg, dim, track, bar);
            if (gpu) stat(c, 2, "GPU", g == null ? "…" : g.optInt(0) + "%", g == null ? "" : g.optInt(3) + "°", g == null ? 0 : g.optInt(0) / 100f, fg, dim, track, bar);
            if (gpu) stat(c, 3, "VRAM", g == null ? "…" : String.format(Locale.UK, "%.1f GB", g.optInt(1) / 1024f), g == null ? "" : "of " + Math.round(g.optInt(2) / 1024f), g == null ? 0 : g.optInt(1) / (float) Math.max(1, g.optInt(2)), fg, dim, track, bar);
        }
    }

    private void stat(Canvas c, int i, String name, String v, String extra, float f, int fg, int dim, int track, int bar) {
        float w = (R - L - 36 * (columns - 1)) / (float) columns, x = L + i * (w + 36);
        style(regular, 24, dim); text(c, name, x, 672);
        style(medium, 32, fg); text(c, v, x, 710);
        float used = t.measureText(v) + 10;
        style(regular, 24, dim); text(c, extra, x + used, 710);
        p.setColor(track); box.set(x, 730, x + w, 736); c.drawRoundRect(box, 3, 3, p);
        p.setColor(bar); box.right = x + Math.max(6, w * Math.min(1, Math.max(0, f))); c.drawRoundRect(box, 3, 3, p);
    }

    private void ask(Canvas c, JSONObject a) {
        int ink = 0xff2a1a00, dim = 0xff5f4000;
        c.drawColor(0xffffb52e);
        badge(c, L, 34, L + 120, 122, 18);
        if (antigravity(a)) art.antigravity(c, L + 60, 78, 66);
        else art.code(c, L + 60, 78, 80);
        style(regular, 36, ink); right(c, lastMinute, R, 94);
        String more = asks.length() > 1 ? "1 of " + asks.length() + "   " : "";
        right(c, more, R - 100, 94);
        style(heavy, 54, ink); t.setLetterSpacing(-0.015f);
        String tool = a.optString("tool"), text = a.optString("text"), why = a.optString("why");
        boolean plain = text.isEmpty();
        text(c, cut(a.optString("p") + (plain ? " needs you" : " needs permission"), 780), L + 148, 98);
        style(regular, 34, ink); text(c, cut(why, R - L), L, 172);
        fits = false;
        if (!plain) {
            float top = why.isEmpty() ? 172 : 222;
            style(regular, 26, dim); text(c, cut(tool + " in " + a.optString("where"), R - L), L, top);
            float boxTop = top + 20, boxBottom = 566;
            List<String> rows = null;
            float size = 34;
            for (float s : new float[]{34, 28, 24}) {
                size = s; style(mono, s, 0xffffe9c0); t.setFontFeatureSettings("liga 0, calt 0");
                rows = wrap(text, R - L - 64);
                if (rows.size() * s * 1.4f + 44 <= boxBottom - boxTop) { fits = true; break; }
            }
            int max = (int) ((boxBottom - boxTop - 44) / (size * 1.4f)), n = Math.min(rows.size(), max);
            p.setColor(ink); box.set(L, boxTop, R, boxTop + n * size * 1.4f + 44); c.drawRoundRect(box, 14, 14, p);
            float y = boxTop + 22 + size;
            for (int i = 0; i < n; i++, y += size * 1.4f) { String r = rows.get(i); c.drawTextRun(r, 0, r.length(), 0, r.length(), L + 32, y, false, t); }
        }
        boolean locked = state.optBoolean("locked", true);
        boolean can = state.optBoolean("can");            // off until the owner turns approving on
        if (antigravity(a)) { answerInAntigravity(c, plain, ink); return; }
        canDeny = !plain && can;
        canApprove = canDeny && fits && a.optBoolean("ok") && !locked;
        float bottom = plain ? 640 : 740;
        if (canDeny) {
            line.setColor(ink); line.setStrokeWidth(4); box.set(deny); box.inset(2, 2); c.drawRoundRect(box, 64, 64, line);
            style(semi, 38, ink); centre(c, "Deny", deny);
            if (canApprove) {
                p.setColor(ink); c.drawRoundRect(approve, 64, 64, p);
                float f = held == null ? 0 : Math.min(1, (SystemClock.uptimeMillis() - heldAt) / (float) HOLD);
                if (f > 0) {
                    c.save(); c.clipRect(approve.left, approve.top, approve.left + approve.width() * f, approve.bottom);
                    p.setColor(0xff6b4a08); c.drawRoundRect(approve, 64, 64, p); c.restore();
                }
                style(semi, 38, 0xfffff3dc); centre(c, "Hold to approve once", approve);
            } else {
                style(semi, 34, ink); text(c, a.optBoolean("pc") ? "This one can only be approved on your PC" : !state.optBoolean("lockknown") ? "Answer on your PC" : locked ? "Unlock your PC to approve" : "Too long to show. Answer on your PC", approve.left + 20, 666);
            }
            bottom = 764;
        }
        style(regular, 26, dim); text(c, !canDeny ? "Answer on your PC" : "Or answer on your PC", L, bottom);
    }

    /** Antigravity can't be answered from here, so the card says where to go instead of offering buttons. */
    private void answerInAntigravity(Canvas c, boolean plain, int ink) {
        if (!plain && !fits) { style(regular, 30, ink); text(c, "Too long to show in full", L, 660); }
        style(semi, 38, ink); text(c, "Answer in Antigravity on your PC", L, 724);
    }

    private void alert(Canvas c, JSONObject a) {
        String k = a.optString("k"), label = "Notice", ic = "info", hint = "Tap to dismiss";
        int bg = 0xff1f1e1d, fg = 0xfffaf9f5, dim = 0xffb7b3a8, mark = 0xffb7b3a8;
        boolean needs = k.equals("needs");
        if (needs) { bg = 0xffffb52e; fg = mark = 0xff2a1a00; dim = 0xff5f4000; label = "Needs you"; ic = "waiting"; hint = "Answer on your PC. Tap to dismiss"; }
        else if (k.equals("done")) { mark = 0xff8fdcae; label = "Finished"; ic = "done"; }
        else if (k.equals("error")) { mark = 0xffff7a6b; label = "Error"; ic = "error"; }
        c.drawColor(bg);
        if (needs) badge(c, 90, 300, 380, 500, 32);
        if (antigravity(a)) art.antigravity(c, 235, 400, needs ? 190 : 290);
        else art.code(c, 235, 400, needs ? 224 : 288);
        countdown(c, a, mark, needs ? 0x382a1a00 : 0x21ffffff);
        style(regular, 36, fg); right(c, lastMinute, R, 94);

        float x = 460, w = R - x;
        style(heavy, 74, fg); t.setLetterSpacing(-0.019f);
        StaticLayout title = block(a.optString("title"), w, 2, 0.84f);
        TextPaint big = new TextPaint(t);
        style(regular, 36, dim);
        StaticLayout body = block(a.optString("body"), w, 5, 1.05f);
        boolean has = body.getText().length() > 0;
        float y = 400 - (58 + title.getHeight() + (has ? 26 + body.getHeight() : 0)) / 2f;
        icon(c, ic, x - 4, y - 2, 38, mark);
        style(semi, 32, fg); text(c, label, x + 50, y + 29);
        y += 58;
        t.set(big); paint(c, title, x, y);
        y += title.getHeight() + 26;
        style(regular, 36, dim); if (has) paint(c, body, x, y);
        style(regular, 26, dim); text(c, hint, x, 740);
    }

    private final Runnable redraw = this::invalidate;

    /** The strip along the bottom. It shrinks to nothing as the alert's time runs out. */
    private void countdown(Canvas c, JSONObject a, int colour, int track) {
        double total = a.optDouble("for", 0) * 1000, left = (a.optDouble("until") - state.optDouble("now")) * 1000 - (SystemClock.uptimeMillis() - stateAt);
        if (!(total > 0)) return;
        float w = (float) (1280 * Math.max(0, Math.min(1, left / total)));
        p.setColor(track); c.drawRect(0, 778, 1280, 800, p);
        p.setColor(colour); c.drawRect(0, 778, w, 800, p);
        removeCallbacks(redraw);         // one timer at a time, however often the screen is drawn
        if (left > 0) postDelayed(redraw, Math.max(33, Math.min(1000, (long) (total / 1280))));    // about a pixel at a time
    }

    private void badge(Canvas c, float l, float top, float r, float bottom, float round) { p.setColor(0xff1f1e1d); box.set(l, top, r, bottom); c.drawRoundRect(box, round, round, p); }
    private StaticLayout block(String s, float w, int lines, float spacing) {
        return StaticLayout.Builder.obtain(s, 0, s.length(), t, (int) w).setMaxLines(lines).setEllipsize(TextUtils.TruncateAt.END)
                .setLineSpacing(0, spacing).setIncludePad(false).build();
    }
    private void paint(Canvas c, StaticLayout l, float x, float y) { c.save(); c.translate(x, y); l.draw(c); c.restore(); }
    private void centre(Canvas c, String s, RectF r) { t.setTextAlign(Paint.Align.CENTER); c.drawText(s, r.centerX(), r.centerY() + t.getTextSize() * 0.34f, t); t.setTextAlign(Paint.Align.LEFT); }

    /** Breaks anywhere, never dropping or moving a character. */
    private List<String> wrap(String s, float w) {
        List<String> out = new ArrayList<>();
        for (String l : s.split("\n", -1)) {
            int i = 0;
            do {
                int n = l.isEmpty() ? 0 : Math.max(1, t.breakText(l, i, l.length(), true, w, null));
                out.add(l.substring(i, i + n)); i += n;
            } while (i < l.length() && out.size() < 200);
        }
        return out;
    }

    private String ago(long at, String st) {
        long m = Math.max(0, System.currentTimeMillis() / 1000 - at) / 60;
        String d = m < 1 ? "now" : m < 60 ? m + " min" : m < 1440 ? m / 60 + " h" : m / 1440 + " d";
        return m < 1 || st.equals("working") || st.equals("waiting") ? d : d + " ago";
    }

    private void icon(Canvas c, String s, float x, float y, float size, int colour) {
        float u = size / 24;
        line.setColor(colour); line.setStrokeWidth(2.6f * u);
        switch (s) {
            case "working":
                box.set(x + 4 * u, y + 4 * u, x + 20 * u, y + 20 * u);
                c.drawArc(box, SystemClock.uptimeMillis() / 1000 % 8 * 45, 250, false, line);
                spin.union((int) x, (int) y, (int) (x + size) + 1, (int) (y + size) + 1);
                break;
            case "done": tick.rewind(); tick.moveTo(x + 5 * u, y + 12.5f * u); tick.lineTo(x + 10 * u, y + 17.5f * u); tick.lineTo(x + 19 * u, y + 6.5f * u); c.drawPath(tick, line); break;
            case "error": c.drawLine(x + 6 * u, y + 6 * u, x + 18 * u, y + 18 * u, line); c.drawLine(x + 18 * u, y + 6 * u, x + 6 * u, y + 18 * u, line); break;
            case "waiting": c.drawLine(x + 12 * u, y + 4 * u, x + 12 * u, y + 14 * u, line); c.drawPoint(x + 12 * u, y + 19.5f * u, line); break;
            case "info": c.drawLine(x + 12 * u, y + 10 * u, x + 12 * u, y + 20 * u, line); c.drawPoint(x + 12 * u, y + 4.5f * u, line); break;
            default: c.drawLine(x + 6 * u, y + 12 * u, x + 18 * u, y + 12 * u, line);
        }
    }

    // --- touch ---
    private final Runnable holding = new Runnable() {
        @Override public void run() {
            if (held == null) return;
            if (asks.length() == 0 || !canApprove || !held.equals(ask().optString("id"))) { held = null; invalidate(); return; }
            if (SystemClock.uptimeMillis() - heldAt >= HOLD) { main.send("decide", "id", held, "d", "allow"); held = null; }
            else postOnAnimation(this);
            invalidate();
        }
    };
    private void onLong() {
        if (!down || !homePress || !calm()) return;
        down = false;
        if (downY > 630) main.openSettings();
        else if (downX < 560 && online) main.send("quiet", "on", !state.optBoolean("quiet"));
    }
    private final Runnable longPress = this::onLong;

    @Override public boolean onTouchEvent(MotionEvent e) {
        float x = e.getX(), y = e.getY();
        boolean settled = SystemClock.uptimeMillis() - shownAt > SETTLE;     // ignore taps meant for the previous screen
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                down = settled; downX = x; downY = y;
                main.send("touch");
                if (settled && canApprove && approve.contains(x, y)) { held = ask().optString("id"); heldAt = SystemClock.uptimeMillis(); post(holding); }
                homePress = calm();
                removeCallbacks(longPress); postDelayed(longPress, y > 630 ? 3000 : LONG);
                break;
            case MotionEvent.ACTION_MOVE:
                if (held != null && !approve.contains(x, y)) { held = null; invalidate(); }
                if (Math.hypot(x - downX, y - downY) > 40) removeCallbacks(longPress);
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
            case MotionEvent.ACTION_CANCEL:
                held = null; down = false; removeCallbacks(longPress); invalidate();
                break;
            case MotionEvent.ACTION_UP:
                removeCallbacks(longPress);
                held = null; invalidate();
                if (!down || !settled) { down = false; break; }
                if (alertOnTop()) main.send("dismiss", "id", alert().optString("id"));
                else if (asks.length() > 0) {
                    if (canDeny && deny.contains(x, y) && deny.contains(downX, downY)) main.send("decide", "id", ask().optString("id"), "d", "deny");
                }
                down = false;
        }
        return true;
    }
}
