package fr.clendax.tempmail;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.widget.Toast;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Iterator;

public class MainActivity extends Activity {
    private WebView web;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        web.setBackgroundColor(0xFF0F172A);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                ouvrir(r.getUrl().toString());
                return true;
            }
        });
        web.addJavascriptInterface(new Pont(), "Android");
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    private void ouvrir(String url) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "Aucune application pour ouvrir ce lien", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.retour&&window.retour()", v -> {
            if (!"true".equals(v)) MainActivity.super.onBackPressed();
        });
    }

    class Pont {
        @JavascriptInterface
        public void req(final String id, final String methode, final String url, final String entetes, final String corps) {
            new Thread(() -> {
                int code = 0;
                String rep = "";
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(20000);
                    c.setRequestMethod(methode);
                    c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android) TempMail/2.0");
                    c.setRequestProperty("Accept", "application/json");
                    if (entetes != null && !entetes.isEmpty()) {
                        JSONObject h = new JSONObject(entetes);
                        Iterator<String> k = h.keys();
                        while (k.hasNext()) { String n = k.next(); c.setRequestProperty(n, h.getString(n)); }
                    }
                    if (corps != null && !corps.isEmpty()) {
                        c.setDoOutput(true);
                        OutputStream o = c.getOutputStream();
                        o.write(corps.getBytes("UTF-8"));
                        o.close();
                    }
                    code = c.getResponseCode();
                    InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
                    if (in != null) {
                        ByteArrayOutputStream bo = new ByteArrayOutputStream();
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
                        in.close();
                        rep = bo.toString("UTF-8");
                    }
                } catch (Exception e) {
                    code = 0;
                    rep = String.valueOf(e.getMessage());
                }
                final String js = "window.__rep(" + JSONObject.quote(id) + "," + code + ",'" +
                        Base64.encodeToString(rep.getBytes(java.nio.charset.StandardCharsets.UTF_8), Base64.NO_WRAP) + "')";
                web.post(() -> web.evaluateJavascript(js, null));
            }).start();
        }

        @JavascriptInterface
        public void copier(String t) {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            cm.setPrimaryClip(ClipData.newPlainText("adresse", t));
        }

        @JavascriptInterface
        public void ouvrirLien(String url) { runOnUiThread(() -> ouvrir(url)); }
    }
}
