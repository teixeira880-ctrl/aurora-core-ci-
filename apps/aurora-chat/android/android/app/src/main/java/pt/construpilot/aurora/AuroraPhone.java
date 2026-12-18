package pt.construpilot.aurora;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Iterator;
import java.util.List;

/** Ponte JavaScript ↔ telemóvel (window.AuroraPhone). Só responde à app local e ao servidor da Aurora. */
public class AuroraPhone {
    static final String SERVIDOR = "71af0a90-ab7d-463e-af9c-e7da1811fa28.pub.instances.scw.cloud";
    /** Reserva na RunPod (quando a Scaleway está esgotada): só este pod, nunca *.proxy.runpod.net inteiro. */
    static final String SERVIDOR_RP = "i5q4ifzsz8tmwo-8080.proxy.runpod.net";
    /** Porteiro: endereço fixo da Aurora (escolhe a GPU ligada). */
    static final String PORTEIRO = "854547a3-aab2-4160-b47c-c04e99c23032.pub.instances.scw.cloud";
    private final Activity act;
    AuroraPhone(Activity a) { act = a; }

    private static boolean permitido() {
        String h = MainActivity.hostAtual;
        return "localhost".equals(h) || SERVIDOR.equals(h) || SERVIDOR_RP.equals(h) || PORTEIRO.equals(h);
    }

    @JavascriptInterface public boolean ativo() { return permitido() && AuroraAccessService.inst != null; }

    @JavascriptInterface public void definicoes() {
        if (!permitido()) return;
        act.startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    @JavascriptInterface public String ecra() {
        AuroraAccessService s = AuroraAccessService.inst;
        if (!permitido() || s == null) return "{\"erro\":\"inativo\"}";
        return s.ecra();
    }

    @JavascriptInterface public String agir(String json) {
        AuroraAccessService s = AuroraAccessService.inst;
        if (!permitido() || s == null) return "{\"ok\":false,\"erro\":\"inativo\"}";
        return s.agir(json);
    }

    @JavascriptInterface public String apps() {
        JSONArray arr = new JSONArray();
        if (!permitido()) return arr.toString();
        PackageManager pm = act.getPackageManager();
        List<ResolveInfo> l = pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0);
        for (ResolveInfo ri : l) {
            try {
                JSONObject o = new JSONObject();
                o.put("nome", ri.loadLabel(pm).toString()); o.put("pacote", ri.activityInfo.packageName);
                arr.put(o);
            } catch (Exception ignored) { }
        }
        return arr.toString();
    }

    @JavascriptInterface public boolean abrirApp(String pacote) {
        if (!permitido()) return false;
        Intent i = act.getPackageManager().getLaunchIntentForPackage(pacote);
        if (i == null) return false;
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        act.startActivity(i);
        return true;
    }

    @JavascriptInterface public void voltarAurora() {
        if (!permitido()) return;
        act.startActivity(new Intent(act, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    /** Modo pedido pela bolha/notificação/assistente ("voz", "texto" ou ""); lido uma só vez. */
    @JavascriptInterface public String modoPendente() {
        if (!permitido()) return "";
        String m = MainActivity.modoPendente; MainActivity.modoPendente = null;
        return m == null ? "" : m;
    }

    /** Assistente sempre à mão (notificação fixa + bolha). */
    @JavascriptInterface public boolean bolhaAtiva() { return permitido() && AuroraBolha.ativa; }
    @JavascriptInterface public boolean podeSobrepor() {
        return android.os.Build.VERSION.SDK_INT < 23 || Settings.canDrawOverlays(act);
    }
    @JavascriptInterface public void bolha(boolean ligar) {
        if (!permitido()) return;
        act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).edit().putBoolean("bolha", ligar).apply();
        if (ligar) {
            if (android.os.Build.VERSION.SDK_INT >= 33 && act.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)
                act.requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 77);
            if (AuroraBolha.ativa) act.stopService(new Intent(act, AuroraBolha.class));   // recria (ex.: bolha autorizada entretanto)
            AuroraBolha.ligar(act);
        } else act.stopService(new Intent(act, AuroraBolha.class));
    }
    /** Abre a autorização «sobrepor a outras apps» (para a bolha flutuante). */
    @JavascriptInterface public void sobreposicao() {
        if (!permitido() || android.os.Build.VERSION.SDK_INT < 23) return;
        act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).edit().putBoolean("bolha", true).apply();   // autorizar a bolha = querer a bolha
        act.startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, android.net.Uri.parse("package:" + act.getPackageName())).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }
    /** Abre «Apps predefinidas» para escolher a Aurora como assistente digital (botão lateral / manter o botão início). */
    @JavascriptInterface public void assistente() {
        if (!permitido()) return;
        try { act.startActivity(new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
        catch (Exception e) { act.startActivity(new Intent(Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); }
    }

    /** Ouvir em segundo plano (serviço de microfone com notificação): ligar/desligar, estado e retomar depois de cada resposta. */
    @JavascriptInterface public boolean voz(boolean ligar, String lingua) {
        if (!permitido()) return false;
        if (!ligar) { AuroraVoz v = AuroraVoz.inst; if (v != null) v.parar(); else act.stopService(new Intent(act, AuroraVoz.class)); return true; }
        if (act.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            act.requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, 78); return false; }
        if (lingua != null && !lingua.isEmpty()) act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).edit().putString("voz_lingua", lingua).apply();
        Intent i = new Intent(act, AuroraVoz.class);
        try { if (android.os.Build.VERSION.SDK_INT >= 26) act.startForegroundService(i); else act.startService(i); return true; }
        catch (Exception e) { return false; }
    }
    @JavascriptInterface public boolean vozAtiva() { return permitido() && AuroraVoz.ativa; }
    @JavascriptInterface public void vozRetomar() { AuroraVoz v = AuroraVoz.inst; if (permitido() && v != null) v.retomar(); }

    /** «Olá Aurora»: liga/desliga a palavra de ativação (ouve sempre; só age quando a frase começa por «Aurora»). */
    @JavascriptInterface public boolean vozPalavra(boolean ligar, String lingua) {
        if (!permitido()) return false;
        act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).edit().putBoolean("voz_palavra", ligar).apply();
        if (ligar) return voz(true, lingua);
        AuroraVoz v = AuroraVoz.inst; if (v != null) v.parar(); return true;
    }
    @JavascriptInterface public boolean vozPalavraLigada() { return act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).getBoolean("voz_palavra", false); }
    /** Diagnóstico para as Definições: o que está ligado e o último estado do microfone. */
    @JavascriptInterface public String diagnostico() {
        org.json.JSONObject o = new org.json.JSONObject();
        try {
            o.put("pagina_autorizada", permitido()); o.put("pagina", MainActivity.hostAtual);
            o.put("acessibilidade", AuroraAccessService.inst != null);
            o.put("sobrepor", android.os.Build.VERSION.SDK_INT < 23 || Settings.canDrawOverlays(act));
            o.put("microfone", act.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED);
            o.put("reconhecimento", android.speech.SpeechRecognizer.isRecognitionAvailable(act));
            o.put("voz_ativa", AuroraVoz.ativa); o.put("voz_estado", AuroraVoz.estado); o.put("palavra", vozPalavraLigada());
            o.put("bolha", AuroraBolha.bolhaVisivel); o.put("apk", act.getPackageManager().getPackageInfo(act.getPackageName(), 0).versionName);
        } catch (Exception ignored) { }
        return o.toString();
    }

    /** Guarda um ficheiro (PDF, imagem, vídeo, 3D, texto) em Transferências e abre-o. Devolve "" se correu bem, ou o erro. */
    @JavascriptInterface public String guardarFicheiro(String nome, String mime, String b64) {
        if (!permitido()) return "página não autorizada";
        try {
            byte[] dados = android.util.Base64.decode(b64, android.util.Base64.DEFAULT);
            String n = nome == null || nome.isEmpty() ? "aurora" : nome.replaceAll("[\\\\/:*?\"<>|]", "_");
            String m = mime == null || mime.isEmpty() ? "application/octet-stream" : mime;
            android.net.Uri uri;
            if (android.os.Build.VERSION.SDK_INT >= 29) {
                android.content.ContentValues v = new android.content.ContentValues();
                v.put(android.provider.MediaStore.Downloads.DISPLAY_NAME, n);
                v.put(android.provider.MediaStore.Downloads.MIME_TYPE, m);
                v.put(android.provider.MediaStore.Downloads.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS + "/Aurora");
                uri = act.getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                if (uri == null) return "o Android recusou criar o ficheiro";
                try (java.io.OutputStream o = act.getContentResolver().openOutputStream(uri)) { o.write(dados); }
            } else {
                java.io.File d = new java.io.File(act.getExternalFilesDir(android.os.Environment.DIRECTORY_DOWNLOADS), n);
                try (java.io.FileOutputStream o = new java.io.FileOutputStream(d)) { o.write(dados); }
                uri = androidx.core.content.FileProvider.getUriForFile(act, act.getPackageName() + ".fileprovider", d);
            }
            final android.net.Uri u = uri;
            act.runOnUiThread(() -> {
                android.widget.Toast.makeText(act, "Guardado em Transferências/Aurora: " + n, android.widget.Toast.LENGTH_LONG).show();
                try { act.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(u, m).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK)); }
                catch (Exception ignored) { }   // sem app para abrir este tipo: fica só guardado
            });
            return "";
        } catch (Exception e) { return e.getClass().getSimpleName() + ": " + e.getMessage(); }
    }

    /** Definições guardadas no telemóvel (uma só cópia para a app local e para os dois servidores). */
    @JavascriptInterface public String cfgLer() {
        if (!permitido()) return "";
        return act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).getString("cfg", "");
    }
    @JavascriptInterface public boolean cfgGuardar(String json) {
        if (!permitido() || json == null || json.length() > 20000) return false;
        act.getSharedPreferences("aurora", Activity.MODE_PRIVATE).edit().putString("cfg", json).apply();
        return true;
    }

    /** Pedido HTTP nativo curto (só para a API da Scaleway: ligar/desligar a GPU a partir da interface do servidor). */
    @JavascriptInterface public String http(String metodo, String url, String cabecalhos, String corpo) {
        JSONObject r = new JSONObject();
        try {
            if (!permitido() || !(url.startsWith("https://api.scaleway.com/") || url.equals("https://api.runpod.io/graphql"))) { r.put("status", 0); r.put("text", "bloqueado"); return r.toString(); }
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setRequestMethod(metodo); c.setConnectTimeout(15000); c.setReadTimeout(30000);
            JSONObject h = new JSONObject(cabecalhos == null || cabecalhos.isEmpty() ? "{}" : cabecalhos);
            for (Iterator<String> it = h.keys(); it.hasNext(); ) { String k = it.next(); c.setRequestProperty(k, h.getString(k)); }
            if (corpo != null && !corpo.isEmpty()) { c.setDoOutput(true); OutputStream os = c.getOutputStream(); os.write(corpo.getBytes("UTF-8")); os.close(); }
            int st = c.getResponseCode();
            InputStream in = st >= 400 ? c.getErrorStream() : c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            if (in != null) { byte[] b = new byte[8192]; int n; while ((n = in.read(b)) > 0) bo.write(b, 0, n); in.close(); }
            r.put("status", st); r.put("text", bo.toString("UTF-8"));
        } catch (Exception e) { try { r.put("status", 0); r.put("text", e.toString()); } catch (Exception ignored) { } }
        return r.toString();
    }

    /* ---- gravação do ecrã (1.16.0) ---- */
    @JavascriptInterface public String gravarEcra() {
        if (!permitido()) return "nao permitido";
        if (!(act instanceof MainActivity)) return "sem atividade";
        if ("a_gravar".equals(AuroraGravacao.estado) || "a_pedir".equals(AuroraGravacao.estado)) return "";
        act.runOnUiThread(() -> { try { ((MainActivity) act).pedirGravacao(); } catch (Exception e) { AuroraGravacao.estado = "erro:" + e.getClass().getSimpleName(); MainActivity.avisarGravacao(); } });
        return "";
    }
    @JavascriptInterface public void pararGravacao() {
        if (!permitido()) return;
        try { act.startService(new Intent(act, AuroraGravacao.class).setAction(AuroraGravacao.PARAR)); } catch (Exception ignored) { }
    }
    @JavascriptInterface public String estadoGravacao() { return permitido() ? AuroraGravacao.estado : ""; }
    /** Devolve o vídeo (MP4 em base64) uma única vez e apaga-o do telemóvel. */
    @JavascriptInterface public String gravacaoBase64() {
        if (!permitido()) return "";
        java.io.File f = AuroraGravacao.ficheiro;
        if (f == null || !f.exists()) return "";
        try {
            byte[] b = new byte[(int) f.length()];
            try (java.io.FileInputStream in = new java.io.FileInputStream(f)) { int o = 0, n; while (o < b.length && (n = in.read(b, o, b.length - o)) > 0) o += n; }
            return android.util.Base64.encodeToString(b, android.util.Base64.NO_WRAP);
        } catch (Exception e) { return ""; }
        finally { f.delete(); AuroraGravacao.ficheiro = null; AuroraGravacao.estado = "parado"; }
    }
}
