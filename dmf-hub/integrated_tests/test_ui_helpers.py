"""Garantias independentes do Streamlit para lógica de apresentação."""
import unittest
from ui_helpers import export_filename, make_summary, safe_html, stable_signature

class UIHelpersTests(unittest.TestCase):
    def test_xss_safe_html(self):
        self.assertNotIn('<script>', safe_html('<script>'))
        self.assertIn('&lt;script&gt;', safe_html('<script>'))
    def test_signature_order_is_stable(self):
        self.assertEqual(stable_signature({'x': 1, 'a': 2}), stable_signature({'a': 2, 'x': 1}))
        self.assertNotEqual(stable_signature({'x': 1}), stable_signature({'x': 2}))
    def test_filename_prevents_path(self):
        name = export_filename('../../empresa\\teste', '2026-01', '2026-08')
        self.assertNotIn('/', name)
        self.assertNotIn('\\', name)
        self.assertTrue(name.endswith('.zip'))
    def test_metrics_do_not_erase_missing(self):
        r = {'resumo': [{'status':'CONCILIADO'}, {'status':'DIFERENÇA'},
                        {'status':'FALTA FONTE'}, {'status':'SEM EVIDÊNCIA'}], 'avisos':[{}]}
        self.assertEqual(make_summary(r), {'comparacoes':4,'conciliadas':1,'diferencas':1,'sem_fonte':2,'avisos':1})
if __name__ == '__main__':
    unittest.main()
