package local.firedash;

import android.app.Activity;
import android.content.*;
import android.database.ContentObserver;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import java.io.File;
import java.util.Calendar;
import org.json.*;

public class Main extends Activity implements Link.Listener {
    private static Link link;               // survives the activity being recreated
    private static Main current;
    private Board board;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private float brightness = -2;

    private final BroadcastReceiver screen = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            boolean on = Intent.ACTION_SCREEN_ON.equals(i.getAction());
            board.awake(on);
            send("screen", "on", on);
        }
    };
    private final Runnable tick = new Runnable() {
        @Override public void run() { dim(); board.tick(); ui.postDelayed(this, 1000); }
    };

    private final ContentObserver slider = new ContentObserver(ui) {
        @Override public void onChange(boolean self) { dim(); }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
                | WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD);
        current = this;
        flip(getPreferences(MODE_PRIVATE).getBoolean("flip", false));
        board = new Board(this);
        setContentView(board);
        IntentFilter f = new IntentFilter(Intent.ACTION_SCREEN_ON);
        f.addAction(Intent.ACTION_SCREEN_OFF);
        registerReceiver(screen, f);
        getContentResolver().registerContentObserver(Settings.System.getUriFor(Settings.System.SCREEN_BRIGHTNESS), false, slider);
        if (link == null) {
            link = new Link(new File(getFilesDir(), "secret"), new Link.Listener() {
                public void message(JSONObject m) { Main a = current; if (a != null) a.message(m); }
                public void connected(boolean on) { Main a = current; if (a != null) a.connected(on); }
                public boolean screenOn() { Main a = current; return a == null || a.screenOn(); }
            });
            link.start();
        }
        ui.post(tick);
    }

    @Override protected void onDestroy() {
        ui.removeCallbacks(tick);
        unregisterReceiver(screen);
        getContentResolver().unregisterContentObserver(slider);
        if (current == this) current = null;
        super.onDestroy();
    }

    @Override public void onBackPressed() { }
    @Override public void onWindowFocusChanged(boolean has) { if (has) board.setSystemUiVisibility(5894); }

    public void message(JSONObject m) { ui.post(() -> board.message(m)); }
    public void connected(boolean on) { ui.post(() -> board.connected(on)); }
    public boolean screenOn() { return ((PowerManager) getSystemService(POWER_SERVICE)).isInteractive(); }

    void send(String type, Object... kv) {
        try {
            JSONObject m = new JSONObject().put("t", type);
            for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
            link.send(m);
        } catch (JSONException e) { throw new IllegalStateException(e); }
    }

    /** Follows the brightness slider. At night the calm screen uses 40% of it; alerts use all of it. */
    void dim() {
        int h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        float want = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
        if ((h >= 22 || h < 7) && board.calm())
            want = Math.max(0.02f, 0.4f * Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, 128) / 255f);
        if (want == brightness) return;
        brightness = want;
        WindowManager.LayoutParams p = getWindow().getAttributes();
        p.screenBrightness = want;
        getWindow().setAttributes(p);
    }

    /** Which way up the tablet stands. Remembered, so it starts the right way round. */
    void flip(boolean on) {
        setRequestedOrientation(on ? android.content.pm.ActivityInfo.SCREEN_ORIENTATION_REVERSE_LANDSCAPE : android.content.pm.ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        getPreferences(MODE_PRIVATE).edit().putBoolean("flip", on).apply();
    }

    void openSettings() { startActivity(new Intent(Settings.ACTION_SETTINGS)); }
}
