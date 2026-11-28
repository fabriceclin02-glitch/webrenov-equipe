package fr.webrenov.equipe;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Pilotage de WebRénov Équipe depuis le téléphone : affiche le tableau de bord de l'ordinateur, sur le même réseau Wi-Fi.
 * L'équipe elle-même tourne sur l'ordinateur : le téléphone n'envoie et ne lit aucun email.
 */
public class MainActivity extends Activity {
    private static final Pattern ADRESSE = Pattern.compile("^(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3}):(\\d{2,5})$");
    private SharedPreferences preferences;
    private WebView web;

    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        preferences = getSharedPreferences("reglages", MODE_PRIVATE);
        String adresse = preferences.getString("adresse", "");
        if (privee(adresse)) ouvrir(adresse);
        else demanderAdresse("");
    }

    /** Seules les adresses d'un réseau privé sont acceptées. */
    static boolean privee(String adresse) {
        Matcher m = ADRESSE.matcher(adresse);
        if (!m.matches()) return false;
        int[] o = new int[4];
        for (int i = 0; i < 4; i++) {
            o[i] = Integer.parseInt(m.group(i + 1));
            if (o[i] > 255) return false;
        }
        int port = Integer.parseInt(m.group(5));
        if (port > 65535) return false;
        return o[0] == 10 || (o[0] == 192 && o[1] == 168) || (o[0] == 172 && o[1] >= 16 && o[1] <= 31)
                || (o[0] == 100 && o[1] >= 64 && o[1] <= 127);
    }

    private void demanderAdresse(String message) {
        web = null;
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER_VERTICAL);
        page.setBackgroundColor(Color.rgb(11, 16, 38));
        int marge = (int) (24 * getResources().getDisplayMetrics().density);
        page.setPadding(marge, marge, marge, marge);

        TextView titre = texte("WebRénov Équipe", 24, Color.rgb(34, 211, 238));
        TextView aide = texte("Sur l'ordinateur : Réglages → Téléphone, cochez l'accès, relancez l'application, "
                + "puis recopiez ici l'adresse affichée. Les deux appareils doivent être sur le même Wi-Fi.", 15, Color.rgb(200, 205, 235));
        final EditText champ = new EditText(this);
        champ.setHint("192.168.1.20:8765");
        champ.setTextColor(Color.WHITE);
        champ.setHintTextColor(Color.GRAY);
        champ.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        champ.setText(preferences.getString("adresse", ""));
        final TextView erreur = texte(message, 14, Color.rgb(251, 191, 36));
        Button bouton = new Button(this);
        bouton.setText("Se connecter");
        bouton.setOnClickListener(v -> {
            String adresse = champ.getText().toString().trim().replace("http://", "").replace("/", "");
            if (!privee(adresse)) {
                erreur.setText("Adresse attendue : celle de votre réseau local, par exemple 192.168.1.20:8765");
                return;
            }
            preferences.edit().putString("adresse", adresse).apply();
            ouvrir(adresse);
        });
        page.addView(titre);
        page.addView(aide);
        page.addView(champ);
        page.addView(bouton);
        page.addView(erreur);
        setContentView(page);
    }

    private TextView texte(String contenu, int taille, int couleur) {
        TextView t = new TextView(this);
        t.setText(contenu);
        t.setTextSize(taille);
        t.setTextColor(couleur);
        t.setPadding(0, 12, 0, 12);
        return t;
    }

    private void ouvrir(final String adresse) {
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(11, 16, 38));
        WebSettings reglages = web.getSettings();
        reglages.setJavaScriptEnabled(true);
        reglages.setAllowFileAccess(false);
        reglages.setAllowContentAccess(false);
        CookieManager.getInstance().setAcceptCookie(true);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView vue, WebResourceRequest requete) {
                Uri u = requete.getUrl();
                if (adresse.equals(u.getEncodedAuthority())) return false;
                if ("https".equals(u.getScheme()) || "http".equals(u.getScheme()))
                    startActivity(new Intent(Intent.ACTION_VIEW, u));   // les maquettes s'ouvrent dans le navigateur
                return true;
            }

            @Override
            public void onReceivedError(WebView vue, WebResourceRequest requete, WebResourceError probleme) {
                if (requete.isForMainFrame())
                    demanderAdresse("Ordinateur injoignable : vérifiez que l'application y est ouverte et que le Wi-Fi est le même.");
            }
        });
        setContentView(web, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        web.loadUrl("http://" + adresse + "/");
    }

    @Override
    public void onBackPressed() {
        if (web != null) demanderAdresse("");
        else super.onBackPressed();
    }
}
