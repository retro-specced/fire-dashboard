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

    private final RectF deny = new RectF(), approve = new RectF();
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
        deny.set(L, 606, 440, 734); approve.set(464, 606, R, 734);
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
        String more = asks.length() > 1 ? "1 of " + asks.length() : "";
        right(c, more, R - 116, 94);
        float room = R - 116 - (more.isEmpty() ? 0 : t.measureText(more) + 20) - (L + 148);
        String tool = a.optString("tool"), text = a.optString("text"), why = a.optString("why"), pc = antigravity(a) ? "Answer in Antigravity on your PC" : "Answer on your PC";
        boolean plain = text.isEmpty();
        JSONObject card = plain ? a.optJSONObject("card") : null;
        String kind = card == null ? "" : card.optString("k");
        int n = card == null ? 0 : card.optInt("n");
        style(heavy, 54, ink); t.setLetterSpacing(-0.015f);
        String says = kind.equals("plan") ? " has a plan ready" : kind.equals("question") ? n > 1 ? " has " + n + " questions" : " has a question" : plain ? " needs you" : " needs permission";
        text(c, cut(a.optString("p"), room - t.measureText(says)) + says, L + 148, 98);      // a long name is shortened, never what it needs
        fits = false;
        if (plain) {
            if (kind.equals("plan")) { plan(c, card, ink, dim); footer(c, "Review it on your PC", n == 0 ? "" : n == 1 ? "1 section" : n + " sections", ink, dim); }
            else {
                if (!kind.equals("question")) paint(c, fit(why, semi, ink, 0, R - L, 500, 1.05f, 64, 52, 42, 34), L, 190);
                else if (n > 1) questions(c, card.optJSONArray("qs"), ink, dim);
                else question(c, card.optJSONArray("qs").optJSONObject(0), ink, dim);
                footer(c, pc, "", ink, dim);
            }
            return;
        }

        boolean locked = state.optBoolean("locked", true);
        canDeny = !antigravity(a) && state.optBoolean("can");
        float top = 192;
        if (!why.isEmpty()) { style(semi, 40, ink); if (t.measureText(why) > R - L) t.setTextSize(32); text(c, cut(why, R - L), L, 190); top = 236; }
        style(regular, 28, dim); text(c, cut(tool + " in " + a.optString("where"), R - L), L, top);
        command(c, text, top + 22, canDeny ? 582 : 704, ink);
        canApprove = canDeny && fits && a.optBoolean("ok") && !locked;
        if (!canDeny) { footer(c, fits ? pc : "Too long to show in full. " + pc, "", ink, dim); return; }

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
            style(semi, 34, ink); text(c, a.optBoolean("pc") ? "This one can only be approved on your PC" : !state.optBoolean("lockknown") ? "Answer on your PC" : locked ? "Unlock your PC to approve" : "Too long to show. Answer on your PC", approve.left + 20, 682);
        }
        style(regular, 26, dim); text(c, "Or answer on your PC", L, 776);
    }

    /** The whole command, as large as it can be. Sets fits, which approving depends on. */
    private void command(Canvas c, String text, float top, float bottom, int ink) {
        List<String> rows = null;
        float size = 0;
        int lines = text.split("\n", -1).length;
        for (float s : new float[]{60, 52, 44, 38, 34, 28, 24}) {
            size = s; style(mono, s, 0xffffe9c0); t.setFontFeatureSettings("liga 0, calt 0");
            rows = wrap(text, R - L - 72);
            fits = rows.size() * s * 1.4f + 44 <= bottom - top && (s <= 38 || rows.size() == lines);     // only small text may wrap
            if (fits) break;
        }
        int n = Math.min(rows.size(), (int) ((bottom - top - 44) / (size * 1.4f)));
        p.setColor(ink); box.set(L, top, R, bottom); c.drawRoundRect(box, 18, 18, p);
        float y = top + (bottom - top - n * size * 1.4f) / 2 + size * 1.05f;
        for (int i = 0; i < n; i++, y += size * 1.4f) { String r = rows.get(i); c.drawTextRun(r, 0, r.length(), 0, r.length(), L + 36, y, false, t); }
    }

    /** One question with its options. The panels are flat on purpose, because they can't be tapped. */
    private void question(Canvas c, JSONObject q, int ink, int dim) {
        JSONArray o = q.optJSONArray("o");
        int n = o == null ? 0 : o.length();
        StaticLayout ask = fit(q.optString("q"), semi, ink, 0, R - L, n == 0 ? 540 : n > 3 ? 165 : 250, 0.93f, 50, 44, 38, 32, 29, 26);
        paint(c, ask, L, 150);
        if (n == 0) return;
        int cols = n == 4 ? 2 : Math.min(n, 3), rows = (n + cols - 1) / cols, gap = 18;
        float top = 150 + ask.getHeight() + 24, w = (R - L - gap * (cols - 1)) / (float) cols, h = (704 - top - gap * (rows - 1)) / rows, px = 28, py = rows > 1 ? 15 : 30;
        StaticLayout[] label = new StaticLayout[n], more = new StaticLayout[n];
        float[][] sizes = {{46, 36}, {40, 33}, {36, 30}, {31, 25}, {28, 23}, {25, 21}};
        for (int k = 0; k < sizes.length; k++) {
            boolean all = true, last = k == sizes.length - 1;
            for (int i = 0; i < n; i++) {
                SpannableString s = new SpannableString((i + 1) + "  " + o.optJSONArray(i).optString(0));
                s.setSpan(new android.text.style.ForegroundColorSpan(dim), 0, 1, 0);
                label[i] = fit(s, heavy, ink, 0, w - 2 * px, last ? h * 0.5f : 9999, 0.9f, sizes[k][0]);
                float left = h - 2 * py - label[i].getHeight() - 8;
                more[i] = fit(o.optJSONArray(i).optString(1), regular, 0xff4a3200, 0, w - 2 * px, last ? Math.max(0, left) : 9999, 0.97f, sizes[k][1]);
                if (more[i].getHeight() > left && more[i].getText().length() > 0 || left < -8) all = false;
            }
            if (all) break;
        }
        for (int i = 0; i < n; i++) {
            float x = L + (i % cols) * (w + gap), y = top + (i / cols) * (h + gap);
            panel(c, x, y, x + w, y + h);
            c.save(); c.clipRect(x, y, x + w, y + h);
            paint(c, label[i], x + px, y + py);
            if (more[i].getText().length() > 0) paint(c, more[i], x + px, y + py + label[i].getHeight() + 8);
            c.restore();
        }
    }

    /** Several questions at once, each with its options on a line below. */
    private void questions(Canvas c, JSONArray qs, int ink, int dim) {
        int n = qs.length(), gap = 18;
        float h = (704 - 152 - gap * (n - 1)) / (float) n;
        for (int i = 0; i < n; i++) {
            JSONObject q = qs.optJSONObject(i);
            JSONArray o = q.optJSONArray("o");
            StringBuilder names = new StringBuilder();
            for (int k = 0; o != null && k < o.length(); k++) names.append(k == 0 ? "" : "   /   ").append(o.optJSONArray(k).optString(0));
            float y = 152 + i * (h + gap), w = R - L - 50 - 56;
            StaticLayout options = fit(names.toString(), regular, 0xff4a3200, 0, w, h * 0.42f, 1, 30, 27, 24);
            boolean any = names.length() > 0;
            StaticLayout ask = fit(q.optString("q"), semi, ink, 0, w, h - 28 - (any ? options.getHeight() + 8 : 0), 1, 36, 32, 28, 25);
            panel(c, L, y, R, y + h);
            float at = y + (h - ask.getHeight() - (any ? options.getHeight() + 8 : 0)) / 2;
            style(heavy, 36, dim); text(c, String.valueOf(i + 1), L + 28, at + 34);
            paint(c, ask, L + 78, at);
            if (any) paint(c, options, L + 78, at + ask.getHeight() + 8);
        }
    }

    private void plan(Canvas c, JSONObject a, int ink, int dim) {
        float y = 152;
        JSONArray s = a.optJSONArray("s");
        int n = s == null ? 0 : s.length();
        if (!a.optString("title").isEmpty()) { StaticLayout l = fit(a.optString("title"), heavy, ink, 0, R - L, 120, 1, 50, 42, 36); paint(c, l, L, y); y += l.getHeight() + 16; }
        if (!a.optString("intro").isEmpty()) { StaticLayout l = fit(a.optString("intro"), regular, ink, 0, R - L, n == 0 ? 704 - y : 170, 1.04f, n == 0 ? 40 : 32, 32, 28); paint(c, l, L, y); y += l.getHeight() + 24; }
        if (n == 0) return;
        panel(c, L, y, R, 704);
        int rows = (n + 1) / 2;
        float each = Math.min(76, (704 - y - 36) / rows), at = y + (704 - y - each * rows) / 2, w = (R - L) / 2f - 56;
        style(semi, Math.min(34, each * 0.68f), ink);
        for (int i = 0; i < n; i++) text(c, cut(s.optString(i), w), L + 32 + (i % 2) * (R - L) / 2f, at + (i / 2) * each + each / 2 + t.getTextSize() * 0.35f);
    }

    private void panel(Canvas c, float l, float top, float r, float bottom) { p.setColor(0x1a2a1a00); box.set(l, top, r, bottom); c.drawRoundRect(box, 20, 20, p); }
    private void footer(Canvas c, String left, String right, int ink, int dim) { style(semi, 32, ink); text(c, left, L, 762); style(regular, 30, dim); right(c, right, R, 762); }

    /** Lays text out at the first size that fits the space. If none does, the smallest one ends with "…". */
    private StaticLayout fit(CharSequence s, Typeface f, int colour, float letters, float w, float h, float spacing, float... sizes) {
        StaticLayout l = null;
        for (int i = 0; i < sizes.length; i++) {
            TextPaint pen = new TextPaint(t);
            pen.setTypeface(f); pen.setTextSize(sizes[i]); pen.setColor(colour); pen.setLetterSpacing(letters); pen.setTextAlign(Paint.Align.LEFT); pen.setFontFeatureSettings("tnum");
            l = StaticLayout.Builder.obtain(s, 0, s.length(), pen, (int) w).setLineSpacing(0, spacing).setIncludePad(false).build();
            if (l.getHeight() <= h) return l;
            if (i == sizes.length - 1) {
                int lines = 1;
                while (lines < l.getLineCount() && l.getLineBottom(lines) <= h) lines++;
                l = StaticLayout.Builder.obtain(s, 0, s.length(), pen, (int) w).setMaxLines(lines).setEllipsize(TextUtils.TruncateAt.END).setLineSpacing(0, spacing).setIncludePad(false).build();
            }
        }
        return l;
    }

    private void alert(Canvas c, JSONObject a) {
        String k = a.optString("k"), label = "Notice", ic = "info";
        int bg = 0xff1f1e1d, fg = 0xfffaf9f5, dim = 0xffb7b3a8, mark = 0xffb7b3a8;
        boolean needs = k.equals("needs");
        if (needs) { bg = 0xffffb52e; fg = mark = 0xff2a1a00; dim = 0xff5f4000; label = "Needs you"; ic = "waiting"; }
        else if (k.equals("done")) { mark = 0xff8fdcae; label = "Finished"; ic = "done"; }
        else if (k.equals("error")) { mark = 0xffff7a6b; label = "Error"; ic = "error"; }
        c.drawColor(bg);
        countdown(c, a, mark, needs ? 0x382a1a00 : 0x21ffffff);
        style(regular, 36, fg); right(c, lastMinute, R, 94);

        float x = needs ? 464 : 370, w = R - x, middle = needs ? 380 : 404;
        if (needs) badge(c, L, middle - 125, L + 340, middle + 125, 32);
        if (antigravity(a)) art.antigravity(c, needs ? L + 170 : 190, middle, needs ? 200 : 230);
        else if (needs) art.code(c, L + 170, middle, 256);
        else art.code(c, 185, middle, 250);

        StaticLayout title = fit(a.optString("title"), heavy, fg, -0.022f, w, needs ? 230 : 90, 0.88f, needs ? 104 : 74, needs ? 84 : 62, needs ? 66 : 50);
        StaticLayout body = fit(a.optString("body"), regular, needs ? fg : 0xffc9c5ba, 0, w, needs ? 160 : 400, 1.06f, needs ? 44 : 36, needs ? 38 : 32, needs ? 32 : 28);
        StaticLayout doing = fit(a.optString("n"), regular, dim, 0, w, 48, 1, 34);
        boolean has = body.getText().length() > 0, busy = doing.getText().length() > 0;
        float y = middle - (54 + title.getHeight() + (has ? 22 + body.getHeight() : 0) + (busy ? 20 + doing.getHeight() : 0)) / 2f;
        icon(c, ic, x - 4, y - 2, 38, mark);
        style(semi, 32, fg); text(c, label, x + 50, y + 29);
        y += 54; paint(c, title, x, y); y += title.getHeight();
        if (has) { y += 22; paint(c, body, x, y); y += body.getHeight(); }
        if (busy) paint(c, doing, x, y + 20);
        if (needs) { style(semi, 32, fg); text(c, "Answer on your PC", L, 742); style(regular, 30, dim); right(c, "Tap to dismiss", R, 742); }
        else { style(regular, 26, dim); text(c, "Tap to dismiss", x, 748); }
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
