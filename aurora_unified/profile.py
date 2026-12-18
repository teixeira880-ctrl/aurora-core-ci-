"""Perfil de instalação (Genesis fase II: fase B e decisões 4, 5 e 6 do CEO).

AURORA_PROFILE=commercial bloqueia no gateway o que não pode ser oferecido comercialmente enquanto não houver decisão,
licença ou validação: o agente do telemóvel (fora da primeira beta), a pesquisa web (desligada até aprovação) e o leitor
PyMuPDF (AGPL-3.0 ou licença comercial). Sem a variável nada muda (perfil por omissão, como até aqui).
O que corre fora do gateway tem a sua própria variável, documentada em docs/aurora-genesis/phase-2/LICENSE_REGISTER.md:
som dos vídeos (MMAudio, CC-BY-NC) -> AURORA_VIDEO_SOM=0 no serviço de vídeo; identificação pela voz -> bloqueada aqui (voice_id) e serviço vozid parado.
Este módulo não decide licenças: aplica a lista aprovada pelo proprietário (BLOCKED)."""
import os
from errors import ApiError

PROFILE = os.environ.get("AURORA_PROFILE", "default").strip().lower() or "default"
# um valor desconhecido (erro de escrita, "comercial", "Commercial ") fecha em vez de abrir: conta como comercial
COMMERCIAL = PROFILE != "default"
BLOCKED = {
    "agent": "Phone agent is not available in this installation",
    "web": "Web search is not available in this installation",
    "pymupdf": "PyMuPDF (AGPL-3.0 or commercial licence) is not used in this installation",
    "voice_id": "Voice identification (biometric data) is not available in this installation",
}


def blocked(component): return COMMERCIAL and component in BLOCKED


def require(component):
    if blocked(component): raise ApiError(403, "feature_unavailable", BLOCKED[component])


def commercial_env_problems(env=None):
    """Settings that contradict the commercial profile (checked by ops tooling and tests; never auto-corrected)."""
    env = os.environ if env is None else env
    p = []
    if env.get("AURORA_WEB_SEARCH") == "1": p.append("AURORA_WEB_SEARCH=1 (pesquisa web ligada)")
    if env.get("AURORA_WEB_DDG") == "1": p.append("AURORA_WEB_DDG=1 (DuckDuckGo: termos por validar)")
    return p
