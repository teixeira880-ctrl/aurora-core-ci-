package pt.construpilot.aurora;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.WindowManager;
import java.io.File;

/** Gravação do ecrã do telemóvel (MediaProjection → MP4 H.264, até 60 s, sem som).
 *  O Android pede sempre autorização ao utilizador antes de cada gravação; a notificação tem o botão «Parar». */
public class AuroraGravacao extends Service {
    static final String CANAL = "aurora_gravacao";
    static final String PARAR = "pt.construpilot.aurora.PARAR_GRAVACAO";
    static final int MAX_MS = 60000;
    /** parado | a_gravar | pronto | recusado | erro:… — lido pela página. */
    static volatile String estado = "parado";
    static volatile File ficheiro = null;
    static Intent dados = null;
    static int codigo = 0;

    private MediaProjection mp;
    private MediaRecorder rec;
    private VirtualDisplay vd;
    private final Handler h = new Handler(Looper.getMainLooper());
    private boolean aGravar = false;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && PARAR.equals(intent.getAction())) { parar(); return START_NOT_STICKY; }
        if (aGravar) return START_NOT_STICKY;
        try {
            notificar();                       // Android 14: o serviço tem de estar em primeiro plano antes de getMediaProjection
            Intent d = dados; dados = null;
            if (d == null) throw new IllegalStateException("sem autorização");
            MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
            mp = mpm.getMediaProjection(codigo, d);
            if (mp == null) throw new IllegalStateException("autorização recusada");
            mp.registerCallback(new MediaProjection.Callback() { @Override public void onStop() { h.post(AuroraGravacao.this::parar); } }, h);

            DisplayMetrics dm = new DisplayMetrics();
            ((WindowManager) getSystemService(WINDOW_SERVICE)).getDefaultDisplay().getRealMetrics(dm);
            float esc = Math.min(1f, 720f / Math.min(dm.widthPixels, dm.heightPixels));   // lado menor ≤ 720 px
            int w = ((int) (dm.widthPixels * esc)) & ~15, hh = ((int) (dm.heightPixels * esc)) & ~15;

            File f = new File(getCacheDir(), "ecra-" + System.currentTimeMillis() + ".mp4");
            rec = Build.VERSION.SDK_INT >= 31 ? new MediaRecorder(this) : new MediaRecorder();
            rec.setVideoSource(MediaRecorder.VideoSource.SURFACE);
            rec.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            rec.setVideoEncoder(MediaRecorder.VideoEncoder.H264);
            rec.setVideoSize(w, hh);
            rec.setVideoFrameRate(30);
            rec.setVideoEncodingBitRate(2_000_000);
            rec.setOutputFile(f.getAbsolutePath());
            rec.prepare();
            vd = mp.createVirtualDisplay("Aurora-gravacao", w, hh, dm.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, rec.getSurface(), null, h);
            rec.start();
            aGravar = true; ficheiro = f; estado = "a_gravar";
            h.postDelayed(this::parar, MAX_MS);
        } catch (Exception e) {
            estado = "erro:" + e.getClass().getSimpleName() + (e.getMessage() != null ? " " + e.getMessage() : "");
            limpar(); stopSelf(); avisarPagina(false);
        }
        return START_NOT_STICKY;
    }

    private void notificar() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CANAL) == null)
            nm.createNotificationChannel(new NotificationChannel(CANAL, "Aurora a gravar o ecrã", NotificationManager.IMPORTANCE_LOW));
        PendingIntent pParar = PendingIntent.getService(this, 31, new Intent(this, AuroraGravacao.class).setAction(PARAR),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CANAL) : new Notification.Builder(this);
        Notification n = b.setSmallIcon(android.R.drawable.presence_video_online)
            .setContentTitle("Aurora está a gravar o ecrã").setContentText("Toca em «Parar» para terminar (máximo 60 s).")
            .setOngoing(true).setContentIntent(pParar)
            .addAction(new Notification.Action.Builder(null, "Parar", pParar).build()).build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(3, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
        else startForeground(3, n);
    }

    private void parar() {
        if (!aGravar) { stopSelf(); return; }
        aGravar = false; h.removeCallbacksAndMessages(null);
        boolean ok = true;
        try { rec.stop(); } catch (Exception e) { ok = false; }
        limpar();
        File f = ficheiro;
        if (ok && f != null && f.length() > 1000) estado = "pronto";
        else { estado = "erro:gravação vazia"; if (f != null) f.delete(); ficheiro = null; }
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE); else stopForeground(true);
        stopSelf();
        avisarPagina(true);
    }

    private void limpar() {
        try { if (rec != null) rec.release(); } catch (Exception ignored) { }
        try { if (vd != null) vd.release(); } catch (Exception ignored) { }
        try { if (mp != null) mp.stop(); } catch (Exception ignored) { }
        rec = null; vd = null; mp = null;
    }

    /** Volta à Aurora e diz à página que a gravação acabou (ou falhou). */
    private void avisarPagina(boolean abrir) {
        if (abrir) {
            try { startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)); } catch (Exception ignored) { }
        }
        MainActivity.avisarGravacao();
    }

    @Override public void onDestroy() { if (aGravar) parar(); super.onDestroy(); }
}
