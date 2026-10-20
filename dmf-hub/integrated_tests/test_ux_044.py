"""Guards against accidentally starting with fictitious accounting balances."""
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parent.parent
if not (ROOT/'src/App.jsx').exists():
    raise unittest.SkipTest('Testes legados v0.4 exigem src/App.jsx não distribuído nesta versão; testes atuais cobrem v0.7')
SOURCE=(ROOT/'src/App.jsx').read_text(encoding='utf-8')
JS=(ROOT/'assets/app.js').read_text(encoding='utf-8')
CSS=(ROOT/'assets/ui.css').read_text(encoding='utf-8')

class UXVersion044Tests(unittest.TestCase):
    def test_no_automatic_demo_on_boot(self):
        effect=re.search(r"useEffect\(\(\)=>\{let active=true;.*?return\(\)=>\{active=false\}\},\[\]\);",SOURCE)
        self.assertIsNotNone(effect)
        self.assertIn('/api/bootstrap',effect.group())
        self.assertNotIn('/api/demo',effect.group())
        self.assertIn("useState('uploaded')",SOURCE)
        self.assertIn('EMPTY_SCOPE',SOURCE)

    def test_empty_state_and_demo_opt_in_are_visible(self):
        self.assertIn('Nenhuma conferência executada',SOURCE)
        self.assertIn('Aguardando arquivos',SOURCE)
        self.assertIn('Visualizar exemplo fictício',SOURCE)
        self.assertIn("onClick={restoreDemo}",SOURCE)
        self.assertIn('setScope({...EMPTY_SCOPE})',SOURCE)
        self.assertIn('setMappings(EMPTY_MAPPINGS.map',SOURCE)
        self.assertIn('ReactDOM.createRoot',JS)

    def test_desktop_sidebar_is_fixed_to_main_offset(self):
        self.assertIn('--dmf-sidebar-width:258px',CSS)
        self.assertIn('width:var(--dmf-sidebar-width)!important',CSS)
        self.assertIn('margin-left:var(--dmf-sidebar-width)',CSS)
        self.assertIn('width:calc(100% - var(--dmf-sidebar-width))',CSS)
        self.assertIn('dmf-sidebar',SOURCE)
        self.assertIn('dmf-content',SOURCE)

    def test_mobile_sidebar_starts_hidden(self):
        self.assertIn('transform:translateX(-101%)',CSS)
        self.assertIn('.dmf-sidebar.is-open{transform:translateX(0)}',CSS)
        self.assertIn('max-width:calc(100vw - 18px)',CSS)
        self.assertIn('aria-label="Abrir menu"',SOURCE)

    def test_engine_is_untouched_vs_prior_release(self):
        original=ROOT.parent/'DMF_Contabil_Hub_v0_4_3'/'engine.py'
        if original.exists(): self.assertEqual(original.read_bytes(), (ROOT/'engine.py').read_bytes())

if __name__=='__main__':unittest.main()
