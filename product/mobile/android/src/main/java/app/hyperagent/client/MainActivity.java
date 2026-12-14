package app.hyperagent.client;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.webkit.*;
import android.widget.*;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;
import java.util.concurrent.*;

/** A single-owner client. Only the chosen server gets an in-app session. */
public final class MainActivity extends Activity {
    private static final int BLUE = 0xff2354da, INK = 0xff15243e, PAPER = 0xfff6f8fc;
    private static final int OPEN = 10, SAVE = 11, MAX_EXPORT = 20 * 1024 * 1024;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private LinearLayout root;
    private volatile String origin;
    private String pendingURL;
    private WebView page;
    private ValueCallback<Uri[]> selection;
    private boolean busy;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        getWindow().setStatusBarColor(PAPER);
        root = new LinearLayout(this);
        root.setBackgroundColor(PAPER);
        root.setOrientation(LinearLayout.VERTICAL);
        if (Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                var pad = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(pad.left, pad.top, pad.right, pad.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(root);
        origin = Workspace.configure(getPreferences(0).getString("server", null));
        if (origin == null) setup(); else connect();
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
    private TextView label(String text, int size, int tint) {
        TextView v = new TextView(this);
        v.setText(text); v.setTextColor(tint); v.setTextSize(size);
        return v;
    }
    private Button button(String text, Runnable fn) {
        Button b = new Button(this);
        b.setAllCaps(false); b.setText(text); b.setTextColor(BLUE);
        b.setMinWidth(0); b.setMinimumWidth(0);
        b.setBackgroundColor(Color.TRANSPARENT); b.setOnClickListener(v -> fn.run());
        return b;
    }
    private void notifyUser(String message) {
        if (!isDestroyed()) Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private void setup() {
        root.removeAllViews();
        ScrollView scroll = new ScrollView(this);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(28), dp(50), dp(28), dp(26));
        scroll.addView(box); root.addView(scroll);
        ImageView mark = new ImageView(this); mark.setImageResource(R.drawable.agent);
        box.addView(mark, dp(48), dp(48));
        TextView title = label("Hyper Agent", 32, INK);
        title.setTypeface(Typeface.DEFAULT_BOLD); title.setPadding(0, dp(22), 0, dp(10));
        box.addView(title);
        box.addView(label("Connect to your private job workspace. Only use a server you trust.", 17, INK));
        EditText field = new EditText(this);
        field.setHint("https://jobs.example.com");
        field.setSingleLine();
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        box.addView(field, new LinearLayout.LayoutParams(-1, dp(88)));
        Button go = button("Open workspace", () -> {
            origin = Workspace.configure(field.getText().toString());
            if (origin == null) {
                field.setError("Use an HTTPS server address without a path or sign-in details.");
                return;
            }
            getPreferences(0).edit().putString("server", origin).apply();
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(field.getWindowToken(), 0);
            connect();
        });
        go.setBackgroundColor(BLUE); go.setTextColor(Color.WHITE);
        box.addView(go, -1, dp(52));
        TextView note = label("This phone remembers the server address. Sign in on the next screen.", 14, 0xff536680);
        note.setPadding(0, dp(18), 0, 0); box.addView(note);
    }

    private boolean trusted(String url) {
        String host = origin;
        return host != null && host.equals(Workspace.httpsOrigin(url));
    }

    private void connect() {
        root.removeAllViews();
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.addView(button("Back", this::back), dp(68), dp(48));
        TextView address = label(origin.substring(8), 14, INK);
        address.setGravity(Gravity.CENTER); address.setSingleLine();
        address.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        bar.addView(address, new LinearLayout.LayoutParams(0, -2, 1));
        bar.addView(button("Menu", this::options), dp(68), dp(48));
        root.addView(bar, -1, dp(48));
        ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progress, -1, dp(2));
        page = new WebView(this);
        root.addView(page, new LinearLayout.LayoutParams(-1, 0, 1));
        WebSettings cfg = page.getSettings();
        cfg.setJavaScriptEnabled(true);
        cfg.setDomStorageEnabled(true);
        cfg.setAllowFileAccess(false);
        cfg.setAllowContentAccess(false);
        cfg.setGeolocationEnabled(false);
        cfg.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        cfg.setSafeBrowsingEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(page, false);
        page.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                String url = req.getUrl().toString();
                if (view != page || !req.isForMainFrame()) return true;
                if (trusted(url)) return false;
                String site = Workspace.httpsOrigin(url);
                boolean mail = url.startsWith("mailto:");
                if (site != null || mail) {
                    new AlertDialog.Builder(MainActivity.this)
                        .setTitle(mail ? "Open your email app?" : "Open this link outside Hyper Agent?")
                        .setMessage(mail ? "Check the message and address before sending." : site)
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("Open", (d,w) -> {
                            try {
                                startActivity(new Intent(mail ? Intent.ACTION_SENDTO : Intent.ACTION_VIEW, req.getUrl()));
                            } catch (ActivityNotFoundException e) { notifyUser("No suitable app installed."); }
                        }).show();
                }
                return true;
            }
            // Form POSTs can bypass shouldOverrideUrlLoading. Restrict their destination too.
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                if (req.isForMainFrame() && !trusted(req.getUrl().toString())) {
                    return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked", null,
                            new ByteArrayInputStream(new byte[0]));
                }
                return null;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError e) {
                if (req.isForMainFrame() && view == page && !isDestroyed() && !isFinishing()) {
                    new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Workspace unavailable")
                        .setMessage("Check the connection, server address and HTTPS certificate.")
                        .setPositiveButton("Retry", (d,w) -> home())
                        .setNegativeButton("Settings", (d,w) -> options()).show();
                }
            }
        });
        page.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView v, int n) {
                progress.setVisibility(n == 100 ? View.INVISIBLE : View.VISIBLE);
                progress.setProgress(n);
            }
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> out, FileChooserParams p) {
                if (v != page || !trusted(v.getUrl()) || selection != null) return false;
                selection = out;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                try { startActivityForResult(intent, OPEN); }
                catch (ActivityNotFoundException e) { finishSelection(null); }
                return true;
            }
        });
        page.setDownloadListener((url, ua, disposition, type, size) -> {
            if (!trusted(url) || pendingURL != null || busy || size > MAX_EXPORT) {
                notifyUser("Use one workspace download at a time, up to 20 MB.");
                return;
            }
            pendingURL = url;
            String name = URLUtil.guessFileName(url, disposition, type).replaceAll("[^a-zA-Z0-9._ -]", "_");
            Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(type == null ? "application/octet-stream" : type).putExtra(Intent.EXTRA_TITLE, name);
            try { startActivityForResult(save, SAVE); }
            catch (ActivityNotFoundException e) { pendingURL = null; notifyUser("No document picker installed."); }
        });
        home();
    }

    private void finishSelection(Uri uri) {
        ValueCallback<Uri[]> cb = selection; selection = null;
        if (cb != null) cb.onReceiveValue(uri == null ? null : new Uri[]{uri});
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri file = result == RESULT_OK && data != null ? data.getData() : null;
        if (file != null && !"content".equals(file.getScheme())) file = null;
        if (request == OPEN) finishSelection(file);
        if (request == SAVE) {
            String url = pendingURL; pendingURL = null;
            if (file != null && trusted(url)) export(url, file);
        }
    }

    // Android's WebView has no attachment body API. Fetch the GET again without forwarding cookies on redirects.
    private void export(String url, Uri file) {
        busy = true;
        String cookie = CookieManager.getInstance().getCookie(url);
        worker.execute(() -> {
            HttpURLConnection con = null;
            boolean success = false;
            try {
                con = (HttpURLConnection) new URL(url).openConnection();
                con.setInstanceFollowRedirects(false);
                con.setUseCaches(false);
                con.setConnectTimeout(15000); con.setReadTimeout(30000);
                if (cookie != null) con.setRequestProperty("Cookie", cookie);
                String disp = con.getHeaderField("Content-Disposition");
                if (con.getResponseCode() != 200 || disp == null ||
                    !disp.toLowerCase(Locale.ROOT).startsWith("attachment")) throw new IOException();
                try (InputStream in = con.getInputStream();
                     ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
                    byte[] buf = new byte[16384]; int n;
                    while ((n = in.read(buf)) != -1) {
                        if (bytes.size() + n > MAX_EXPORT || Thread.currentThread().isInterrupted()) throw new IOException();
                        bytes.write(buf, 0, n);
                    }
                    if (bytes.size() == 0) throw new IOException();
                    try (OutputStream stream = getContentResolver().openOutputStream(file, "wt")) {
                        if (stream == null) throw new IOException();
                        bytes.writeTo(stream);
                    }
                }
                success = true;
            } catch (IOException | RuntimeException ignored) {
                // Do not include private file paths, URLs or cookies in logs.
            } finally {
                if (con != null) con.disconnect();
                String msg = success ? "File saved." : "Could not save. Check sign-in and try again.";
                runOnUiThread(() -> { busy = false; notifyUser(msg); });
            }
        });
    }

    private void home() { if (page != null) page.loadUrl(origin + "/"); }

    private void options() {
        new AlertDialog.Builder(this).setTitle(origin)
            .setItems(new String[]{"Reload workspace", "Forget this workspace"}, (d,i) -> {
                if (i == 0) home();
                else if (busy) notifyUser("Wait for the download to finish.");
                else new AlertDialog.Builder(this).setTitle("Clear sign-in and server address?")
                    .setMessage("Saved exports and jobs on the server will remain.")
                    .setNegativeButton("Cancel", null).setPositiveButton("Forget", (a,b) -> {
                        getPreferences(0).edit().clear().apply();
                        origin = null; page.clearCache(true); closePage();
                        WebStorage.getInstance().deleteAllData();
                        CookieManager.getInstance().removeAllCookies(ok -> {
                            if (!isDestroyed()) setup();
                        });
                    }).show();
            }).show();
    }

    private void back() {
        if (page != null && page.canGoBack()) page.goBack();
        else if (page == null) finish();
        else moveTaskToBack(true);
    }
    @Override public void onBackPressed() { back(); }

    private void closePage() {
        finishSelection(null);
        if (page != null) {
            WebView old = page; page = null;
            root.removeAllViews(); old.stopLoading(); old.destroy();
        }
    }
    @Override protected void onDestroy() {
        closePage(); worker.shutdownNow(); super.onDestroy();
    }
}
