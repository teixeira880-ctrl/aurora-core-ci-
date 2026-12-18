package pt.construpilot.aurora;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Base64;
import androidx.core.app.NotificationCompat;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Escuta em segundo plano SEM o reconhecimento do Google (que falha com a app em segundo plano em muitos Samsung):
 * a própria Aurora grava o microfone (serviço de microfone com notificação), deteta quando alguém fala
 * e envia cada frase ao servidor da Aurora para transcrever (o mesmo pedido «so_transcrever» da app).
 * Com «Olá Aurora» ligado, só as frases começadas por «Aurora» são pedidos. «Aurora, desliga» / «para» / Parar desligam.
 */
public class AuroraVoz extends Service {
    static final String CANAL = "aurora_voz";
    static final String PARAR = "pt.construpilot.aurora.VOZ_PARAR";
    static volatile boolean ativa = false;
    static volatile AuroraVoz inst = null;
    static volatile String estado = "desligado";
    static final Pattern FIM = Pattern.compile("^\\s*(ok\\s+)?(podes\\s+parar|p[aá]ra(r)?(\\s+de\\s+ouvir)?|desliga(r)?|chega|basta|adeus|tchau|"
        + "arr[eê]te(r)?|stop|stoppe|d[eé]sactive|det[eé]n(te)?|para ya|that's all)\\b.*", Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    static final Pattern ACORDA = Pattern.compile("^\\s*(?:(?:ol[aá]|oi|ei|hey|ok|bonjour|salut|coucou|hola|hello|hi)[\\s,!.]+)?au?rora\\b[\\s,!.:]*(.*)$",
        Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE | Pattern.DOTALL);

    private static final int SR = 16000;
    private final Handler h = new Handler(Looper.getMainLooper());
    private volatile boolean pausa = false;
    private Thread fio;
    private long armadoAte = 0;
    private int contaNivel = 0;
    private final Runnable retomaForcada = () -> { pausa = false; mostra("a ouvir"); };
    private NotificationCompat.Builder nb;
    /** Estado visível na notificação (e no diagnóstico): o utilizador vê o que a Aurora ouviu e o que está a fazer. */
    private void mostra(String e) {
        estado = e;
        h.post(() -> { try { if (nb != null && ativa) ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).notify(2, nb.setContentText(e).build()); } catch (Exception ignored) { } });
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && PARAR.equals(intent.getAction())) { parar(); return START_NOT_STICKY; }
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CANAL) == null)
            nm.createNotificationChannel(new NotificationChannel(CANAL, "Aurora a ouvir", NotificationManager.IMPORTANCE_LOW));
        PendingIntent pParar = PendingIntent.getService(this, 9, new Intent(this, AuroraVoz.class).setAction(PARAR),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        PendingIntent pAbrir = PendingIntent.getActivity(this, 8, new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        boolean palavra = getSharedPreferences("aurora", MODE_PRIVATE).getBoolean("voz_palavra", false);
        nb = new NotificationCompat.Builder(this, CANAL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now).setContentTitle("Aurora está a ouvir")
            .setContentText(palavra ? "Diz «Olá Aurora …» e o pedido. «Aurora, desliga» para parar." : "Diz o que queres. «Para» para parar.")
            .setContentIntent(pAbrir).addAction(0, "■ Parar", pParar).setOngoing(true).setShowWhen(false).setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_LOW);
        android.app.Notification n = nb.build();
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(2, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            else startForeground(2, n);
        } catch (Exception e) { estado = "o Android recusou ligar o microfone: " + e.getClass().getSimpleName(); stopSelf(); return START_NOT_STICKY; }
        ativa = true; inst = this; pausa = false;
        if (fio == null || !fio.isAlive()) { fio = new Thread(this::ciclo, "aurora-voz"); fio.start(); }
        return START_NOT_STICKY;
    }

    /** Grava, deteta a fala por energia (com o ruído de fundo medido), corta a frase depois de ~1,2 s de silêncio. */
    private void ciclo() {
        int min = AudioRecord.getMinBufferSize(SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioRecord rec;
        try {
            // VOICE_COMMUNICATION liga o tratamento de voz do telemóvel (redução de ruído, cancelamento de eco, vários microfones)
            rec = new AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, SR));
            int sid = rec.getAudioSessionId();
            try { if (android.media.audiofx.NoiseSuppressor.isAvailable()) { android.media.audiofx.NoiseSuppressor ns = android.media.audiofx.NoiseSuppressor.create(sid); if (ns != null) ns.setEnabled(true); } } catch (Exception ignored) { }
            try { if (android.media.audiofx.AcousticEchoCanceler.isAvailable()) { android.media.audiofx.AcousticEchoCanceler ec = android.media.audiofx.AcousticEchoCanceler.create(sid); if (ec != null) ec.setEnabled(true); } } catch (Exception ignored) { }
            rec.startRecording();
        } catch (Exception e) { estado = "microfone indisponível: " + e.getClass().getSimpleName(); h.post(this::parar); return; }
        mostra("a ouvir");
        short[] buf = new short[SR / 10];   // blocos de 100 ms
        ByteArrayOutputStream frase = new ByteArrayOutputStream();
        double ruido = 300; boolean falando = false; int silencio = 0, blocos = 0;
        while (ativa) {
            int n = rec.read(buf, 0, buf.length);
            if (n <= 0) continue;
            if (pausa) { if (falando) { falando = false; frase.reset(); } continue; }
            double s = 0; for (int i = 0; i < n; i++) s += (double) buf[i] * buf[i];
            double rms = Math.sqrt(s / n);
            boolean voz = rms > Math.max(250, ruido * 2.5);   // o tratamento de voz (VOICE_COMMUNICATION) baixa o nível: limiar relativo ao ruído
            if (++contaNivel % 50 == 0 && !falando) mostra("a ouvir · ruído " + (int) ruido + " · nível " + (int) rms);   // a cada 5 s, para o diagnóstico
            if (!falando) {
                ruido = ruido * 0.95 + rms * 0.05;
                if (voz) { falando = true; silencio = 0; blocos = 0; frase.reset(); }
            }
            if (falando) {
                for (int i = 0; i < n; i++) { frase.write(buf[i] & 0xff); frase.write((buf[i] >> 8) & 0xff); }
                blocos++; silencio = voz ? 0 : silencio + 1;
                if (silencio >= 12 || blocos >= 150) {   // 1,2 s de silêncio ou 15 s
                    falando = false;
                    if (blocos - silencio >= 4) tratar(frase.toByteArray());   // ignora ruídos curtos (< 0,4 s de voz)
                    frase.reset();
                }
            }
        }
        try { rec.stop(); rec.release(); } catch (Exception ignored) { }
    }

    private void tratar(byte[] pcm) {
        mostra("a perceber o que disseste…");
        String t = transcrever(pcm);
        if (t == null) return;   // o estado já diz porquê
        t = t.trim();
        if (t.isEmpty()) { mostra("a ouvir"); return; }
        boolean palavra = getSharedPreferences("aurora", MODE_PRIVATE).getBoolean("voz_palavra", false);
        if (palavra) {
            Matcher m = ACORDA.matcher(t);
            if (m.matches()) {
                t = m.group(1).trim();
                if (t.isEmpty()) { armadoAte = System.currentTimeMillis() + 8000; mostra("sim? diz o pedido"); bip(); return; }
            } else if (System.currentTimeMillis() > armadoAte) { mostra("ouvi «" + corta(t) + "» — começa por «Olá Aurora»"); return; }
            armadoAte = 0;
            if (FIM.matcher(t).matches() && t.split("\\s+").length <= 5) {
                getSharedPreferences("aurora", MODE_PRIVATE).edit().putBoolean("voz_palavra", false).apply(); h.post(this::parar); return; }
        } else if (FIM.matcher(t).matches() && t.split("\\s+").length <= 5) { h.post(this::parar); return; }
        mostra("a tratar: «" + corta(t) + "»"); bip();
        pausa = true; h.removeCallbacks(retomaForcada); h.postDelayed(retomaForcada, 15000);   // volta a ouvir no máximo 15 s depois
        final String pedido = t;
        MainActivity.modoPendente = "voz:" + pedido;
        h.post(() -> {
            try { startActivity(new Intent(AuroraVoz.this, MainActivity.class).setAction(AuroraBolha.ACAO_MODO).putExtra("modo", "voz:" + pedido)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)); }
            catch (Exception e) { estado = "não consegui abrir a Aurora: " + e.getClass().getSimpleName(); }
        });
    }

    private static String corta(String t) { return t.length() > 60 ? t.substring(0, 60) + "…" : t; }

    private void bip() {
        try { new android.media.ToneGenerator(android.media.AudioManager.STREAM_NOTIFICATION, 60).startTone(android.media.ToneGenerator.TONE_PROP_ACK, 150); } catch (Exception ignored) { }
    }

    /** Envia a frase (WAV 16 kHz) ao servidor da Aurora com a chave guardada no telemóvel; devolve o texto ou null. */
    private String transcrever(byte[] pcm) {
        try {
            JSONObject cfg = new JSONObject(getSharedPreferences("aurora", MODE_PRIVATE).getString("cfg", "{}"));
            String base = cfg.optString("base", ""), key = cfg.optString("key", "");
            if (base.isEmpty() || key.isEmpty()) { mostra("falta a ligação à Aurora nas Definições da app"); return null; }
            String b64 = Base64.encodeToString(wav(pcm), Base64.NO_WRAP);
            JSONObject f = new JSONObject().put("filename", "voz.wav").put("data_base64", b64);
            JSONObject corpo = new JSONObject().put("input", "")
                .put("options", new JSONObject().put("voz", true).put("so_transcrever", true).put("minha_voz", true)).put("files", new JSONArray().put(f));
            HttpURLConnection c = (HttpURLConnection) new URL(base.replaceAll("/+$", "") + "/aurora/run").openConnection();
            c.setRequestMethod("POST"); c.setConnectTimeout(15000); c.setReadTimeout(60000); c.setDoOutput(true);
            c.setRequestProperty("Authorization", "Bearer " + key); c.setRequestProperty("Content-Type", "application/json");
            OutputStream os = c.getOutputStream(); os.write(corpo.toString().getBytes("UTF-8")); os.close();
            int st = c.getResponseCode();
            InputStream in = st >= 400 ? c.getErrorStream() : c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            if (in != null) { byte[] b = new byte[8192]; int k; while ((k = in.read(b)) > 0) bo.write(b, 0, k); in.close(); }
            if (st == 400) {   // «não percebi» ou «não é a voz do dono»: ignora e continua
                mostra(bo.toString("UTF-8").contains("outra_voz") ? "ouvi outra voz — ignorei" : "a ouvir"); return ""; }   // «não percebi o áudio»: ruído, segue
            if (st != 200) { mostra("o servidor respondeu " + st + " (GPU desligada?) — continuo a ouvir"); return null; }
            return new JSONObject(bo.toString("UTF-8")).optString("transcricao", "");
        } catch (Exception e) { mostra("sem ligação ao servidor (" + e.getClass().getSimpleName() + ") — continuo a ouvir"); return null; }
    }

    private static byte[] wav(byte[] pcm) {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        int len = pcm.length, br = SR * 2;
        byte[] hd = {'R','I','F','F', 0,0,0,0, 'W','A','V','E', 'f','m','t',' ', 16,0,0,0, 1,0, 1,0,
            (byte) SR, (byte) (SR >> 8), (byte) (SR >> 16), (byte) (SR >> 24), (byte) br, (byte) (br >> 8), (byte) (br >> 16), (byte) (br >> 24),
            2,0, 16,0, 'd','a','t','a', 0,0,0,0};
        int rl = 36 + len; hd[4] = (byte) rl; hd[5] = (byte) (rl >> 8); hd[6] = (byte) (rl >> 16); hd[7] = (byte) (rl >> 24);
        hd[40] = (byte) len; hd[41] = (byte) (len >> 8); hd[42] = (byte) (len >> 16); hd[43] = (byte) (len >> 24);
        o.write(hd, 0, hd.length); o.write(pcm, 0, len);
        return o.toByteArray();
    }

    /** A página acabou de tratar do pedido: volta a ouvir. */
    void retomar() { h.post(() -> { h.removeCallbacks(retomaForcada); h.postDelayed(() -> { pausa = false; mostra("a ouvir"); }, 600); }); }

    void parar() {
        ativa = false; inst = null; h.removeCallbacksAndMessages(null);
        if (estado.startsWith("a ouvir") || estado.startsWith("pedido") || estado.startsWith("acordada") || estado.startsWith("a transcrever")) estado = "desligado";
        MainActivity.modoPendente = "voz_parou";
        stopForeground(true); stopSelf();
    }

    @Override public void onDestroy() { ativa = false; inst = null; super.onDestroy(); }
}
