package local.firedash;

import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONObject;

/** Keeps the connection to the PC open. The socket only exists while the USB cable is connected. */
class Link extends Thread {
    interface Listener { void message(JSONObject m); void connected(boolean on); boolean screenOn(); }

    private final File secret;
    private final Listener listener;
    private final ExecutorService out = Executors.newSingleThreadExecutor();
    private volatile OutputStream stream;

    Link(File secret, Listener l) { super("link"); this.secret = secret; listener = l; setDaemon(true); }

    void send(JSONObject m) {
        OutputStream s = stream;
        if (s == null) return;
        byte[] b = (m + "\n").getBytes(StandardCharsets.UTF_8);
        out.execute(() -> { try { s.write(b); s.flush(); } catch (IOException e) { /* the reader notices and reconnects */ } });
    }

    private byte[] readSecret() throws IOException {
        try (BufferedReader r = new BufferedReader(new FileReader(secret))) {
            return String.valueOf(r.readLine()).trim().getBytes(StandardCharsets.UTF_8);
        }
    }

    @Override public void run() {
        while (true) {
            try (LocalSocket s = new LocalSocket()) {
                s.connect(new LocalSocketAddress("fire-dashboard", LocalSocketAddress.Namespace.ABSTRACT));
                s.setSoTimeout(12000);
                BufferedReader in = new BufferedReader(new InputStreamReader(s.getInputStream(), StandardCharsets.UTF_8));
                String nonce = new JSONObject(String.valueOf(in.readLine())).getString("n");
                byte[] key = readSecret();
                Mac mac = Mac.getInstance("HmacSHA256");
                mac.init(new SecretKeySpec(key, "HmacSHA256"));
                StringBuilder hex = new StringBuilder();
                for (byte b : mac.doFinal(nonce.getBytes(StandardCharsets.UTF_8))) hex.append(String.format("%02x", b));
                OutputStream o = s.getOutputStream();
                o.write((new JSONObject().put("mac", hex.toString()).put("screen", listener.screenOn()) + "\n").getBytes(StandardCharsets.UTF_8));
                boolean first = true;
                for (String line; (line = in.readLine()) != null; ) {
                    JSONObject m = new JSONObject(line);
                    if (first) { stream = o; listener.connected(true); first = false; }
                    listener.message(m);
                }
            } catch (Exception e) {
                // Unplugged, the bridge isn't running, or the secret is missing. Try again shortly.
            }
            if (stream != null) { stream = null; listener.connected(false); }
            try { Thread.sleep(2000); } catch (InterruptedException e) { return; }
        }
    }
}
