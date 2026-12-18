package pt.construpilot.aurora;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebView;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.WebViewListener;

public class MainActivity extends BridgeActivity {
    /** Página atual do WebView: o controlo do telemóvel só responde à app local e ao servidor da Aurora. */
    static volatile String hostAtual = "localhost";
    /** Modo pedido pela bolha, pela notificação ou pelo botão de assistente: "voz" ou "texto". A página lê-o uma vez. */
    static volatile String modoPendente = null;
    /** Atividade aberta (para a gravação do ecrã avisar a página). */
    static java.lang.ref.WeakReference<MainActivity> inst = new java.lang.ref.WeakReference<>(null);
    static final int PEDIDO_GRAVACAO = 7301;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        inst = new java.lang.ref.WeakReference<>(this);
        guardarModo(getIntent());
        if (bridge == null) return;
        WebView wv = bridge.getWebView();
        wv.addJavascriptInterface(new AuroraPhone(this), "AuroraPhone");
        bridge.addWebViewListener(new WebViewListener() {
            @Override public void onPageStarted(WebView w) { atualizar(w); }
            @Override public void onPageLoaded(WebView w) { atualizar(w); avisarPagina(); }
        });
        wv.reload();   // a interface nativa só fica visível a partir do próximo carregamento
        if (getSharedPreferences("aurora", MODE_PRIVATE).getBoolean("bolha", false) && !AuroraBolha.ativa) {
            try { AuroraBolha.ligar(this); } catch (Exception ignored) { }
        }
    }

    /** Ao voltar à app (ex.: depois de autorizar «sobrepor a outras apps»), mostra a bolha se o assistente estiver ligado. */
    @Override
    public void onResume() {
        super.onResume();
        if (getSharedPreferences("aurora", MODE_PRIVATE).getBoolean("voz_palavra", false) && !AuroraVoz.ativa) {   // «Olá Aurora» volta a ouvir ao abrir a app
            try { Intent v = new Intent(this, AuroraVoz.class); if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(v); else startService(v); } catch (Exception ignored) { }
        }
        if (!getSharedPreferences("aurora", MODE_PRIVATE).getBoolean("bolha", false)) return;
        boolean pode = android.os.Build.VERSION.SDK_INT < 23 || android.provider.Settings.canDrawOverlays(this);
        if (!AuroraBolha.ativa || (pode && !AuroraBolha.bolhaVisivel)) {
            try { AuroraBolha.ligar(this); } catch (Exception ignored) { }
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (guardarModo(intent)) avisarPagina();
    }

    /** ASSIST (botão lateral / assistente do Android) e VOICE_COMMAND abrem já a ouvir. */
    private static boolean guardarModo(Intent i) {
        if (i == null) return false;
        String a = i.getAction();
        String m = null;
        if (AuroraBolha.ACAO_MODO.equals(a)) {
            String x = i.getStringExtra("modo");
            m = x != null && x.startsWith("voz:") ? x : "texto".equals(x) ? "texto" : "voz";   // «voz:frase» = frase ouvida em segundo plano
        }
        else if (Intent.ACTION_ASSIST.equals(a) || Intent.ACTION_VOICE_COMMAND.equals(a)) m = "voz";
        if (m == null) return false;
        modoPendente = m;
        return true;
    }

    /** Pede ao Android a autorização para gravar o ecrã (o sistema mostra sempre o seu próprio aviso). */
    void pedirGravacao() {
        android.media.projection.MediaProjectionManager mpm = (android.media.projection.MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
        AuroraGravacao.estado = "a_pedir";
        startActivityForResult(mpm.createScreenCaptureIntent(), PEDIDO_GRAVACAO);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PEDIDO_GRAVACAO) return;
        if (resultCode != RESULT_OK || data == null) { AuroraGravacao.estado = "recusado"; avisarGravacao(); return; }
        AuroraGravacao.codigo = resultCode; AuroraGravacao.dados = data;
        Intent g = new Intent(this, AuroraGravacao.class);
        try { if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(g); else startService(g); }
        catch (Exception e) { AuroraGravacao.estado = "erro:" + e.getClass().getSimpleName(); avisarGravacao(); return; }
        moveTaskToBack(true);   // sai da Aurora para o utilizador gravar o que quiser
    }

    /** Diz à página que o estado da gravação mudou (pronta, recusada ou com erro). */
    static void avisarGravacao() {
        MainActivity a = inst.get();
        if (a == null || a.bridge == null) return;
        a.runOnUiThread(() -> { try { a.bridge.getWebView().evaluateJavascript("window.auroraGravacao && auroraGravacao()", null); } catch (Exception ignored) { } });
    }

    private void avisarPagina() {
        if (modoPendente == null || bridge == null) return;
        try { bridge.getWebView().evaluateJavascript("window.auroraVerModo && auroraVerModo()", null); } catch (Exception ignored) { }
    }

    private static void atualizar(WebView w) {
        try { String h = Uri.parse(w.getUrl()).getHost(); hostAtual = h == null ? "" : h; } catch (Exception e) { hostAtual = ""; }
    }
}
