"""Aurora — voz humana local (Piper). Uso: falar.py MODELO.onnx SAIDA.wav [ritmo]  (texto pelo stdin).
ritmo > 1 fala mais devagar. Funciona com piper-tts 1.2 (synthesize) e 1.3+ (synthesize_wav + SynthesisConfig)."""
import sys, wave
try: from piper_tts.voice import PiperVoice
except ImportError: from piper.voice import PiperVoice

modelo, saida = sys.argv[1], sys.argv[2]
ritmo = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
texto = sys.stdin.read().strip()
if not texto: sys.exit("texto vazio")
voz = PiperVoice.load(modelo)
with wave.open(saida, "wb") as w:
    if hasattr(voz, "synthesize_wav"):
        try:
            from piper_tts import SynthesisConfig
        except ImportError:
            from piper import SynthesisConfig
        voz.synthesize_wav(texto, w, syn_config=SynthesisConfig(length_scale=ritmo))
    else:
        voz.synthesize(texto, w, length_scale=ritmo)
print("ok")
