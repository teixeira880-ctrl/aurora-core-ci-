package pt.construpilot.aurora;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.PixelFormat;
import android.os.Build;
import android.os.IBinder;
import android.provider.Settings;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.ImageView;
import androidx.core.app.NotificationCompat;

/**
 * Assistente sempre à mão: notificação fixa (Falar / Escrever) e, se o utilizador autorizar
 * «sobrepor a outras apps», uma bolha flutuante. Toque = falar; toque longo = escrever.
 * Não grava nada em segundo plano: o microfone só abre quando a app Aurora vem para a frente.
 */
public class AuroraBolha extends Service {
    static final String CANAL = "aurora_assistente";
    static final String ACAO_MODO = "pt.construpilot.aurora.MODO";
    static volatile boolean ativa = false;
    static volatile boolean bolhaVisivel = false;
    private WindowManager wm;
    private View bolha;

    static Intent intentModo(Context c, String modo) {
        return new Intent(c, MainActivity.class).setAction(ACAO_MODO).putExtra("modo", modo)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
    }

    private PendingIntent pi(String modo, int req) {
        return PendingIntent.getActivity(this, req, intentModo(this, modo), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CANAL) == null) {
            NotificationChannel ch = new NotificationChannel(CANAL, "Assistente Aurora", NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        android.app.Notification n = new NotificationCompat.Builder(this, CANAL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle("Aurora")
            .setContentText("Toque para falar com a Aurora")
            .setContentIntent(pi("voz", 1))
            .addAction(0, "🎤 Falar", pi("voz", 2))
            .addAction(0, "⌨ Escrever", pi("texto", 3))
            .setOngoing(true).setShowWhen(false)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build();
        if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else startForeground(1, n);
        ativa = true;
        mostrarBolha();
        return START_STICKY;
    }

    private void mostrarBolha() {
        if (bolha != null) return;
        if (Build.VERSION.SDK_INT >= 23 && !Settings.canDrawOverlays(this)) return;
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        ImageView iv = new ImageView(this);
        iv.setImageResource(R.mipmap.ic_launcher_round);
        iv.setContentDescription("Aurora");
        int lado = (int) (56 * getResources().getDisplayMetrics().density);
        final WindowManager.LayoutParams p = new WindowManager.LayoutParams(lado, lado,
            Build.VERSION.SDK_INT >= 26 ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY : WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        p.x = getSharedPreferences("aurora", MODE_PRIVATE).getInt("bolha_x", 0);
        p.y = getSharedPreferences("aurora", MODE_PRIVATE).getInt("bolha_y", 400);
        iv.setOnTouchListener(new View.OnTouchListener() {
            float tx, ty; int px, py; long t0; boolean moveu;
            @Override public boolean onTouch(View v, MotionEvent e) {
                switch (e.getAction()) {
                    case MotionEvent.ACTION_DOWN:
                        tx = e.getRawX(); ty = e.getRawY(); px = p.x; py = p.y; t0 = System.currentTimeMillis(); moveu = false; return true;
                    case MotionEvent.ACTION_MOVE:
                        int dx = (int) (e.getRawX() - tx), dy = (int) (e.getRawY() - ty);
                        if (Math.abs(dx) > 12 || Math.abs(dy) > 12) moveu = true;
                        if (moveu) { p.x = px + dx; p.y = py + dy; try { wm.updateViewLayout(v, p); } catch (Exception ignored) { } }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (moveu) {
                            getSharedPreferences("aurora", MODE_PRIVATE).edit().putInt("bolha_x", p.x).putInt("bolha_y", p.y).apply();
                        } else {
                            boolean longo = System.currentTimeMillis() - t0 > 550;
                            try { startActivity(intentModo(AuroraBolha.this, longo ? "texto" : "voz")); } catch (Exception ignored) { }
                        }
                        return true;
                }
                return false;
            }
        });
        try { wm.addView(iv, p); bolha = iv; bolhaVisivel = true; } catch (Exception ignored) { }
    }

    @Override public void onDestroy() {
        ativa = false; bolhaVisivel = false;
        if (bolha != null && wm != null) { try { wm.removeView(bolha); } catch (Exception ignored) { } }
        bolha = null;
        super.onDestroy();
    }

    static void ligar(Context c) {
        Intent i = new Intent(c, AuroraBolha.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
    }
}
