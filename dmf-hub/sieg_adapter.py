"""Backend boundary for future official SIEG homologation. No production sync."""
import os
from dataclasses import dataclass
@dataclass(frozen=True)
class SiegConfig:
    enabled: bool=False
    @property
    def configured(self):return bool(os.environ.get('DMF_SIEG_API_KEY','').strip())
class SiegAdapter:
    def status(self):return {'configured':SiegConfig().configured,'enabled':False,'stage':'HOMOLOGACAO_PENDENTE'}
    def fetch_xmls(self,*args,**kwargs):
        raise RuntimeError('Sincronização bloqueada: validar documentação oficial, contrato, escopo, credencial nova e autorização antes de habilitar transporte.')
