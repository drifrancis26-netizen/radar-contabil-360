from radar_history import series_from_audits


def record(start,end,period_count,code='9',balance='500.00',scope='CONSOLIDADO',complete=True,unmapped=0):
 return dict(filename=f'balance-{end}.pdf',saved_at=end,metadata=dict(start=start,end=end,scope=scope,complete=complete,rejected_count=0,unmapped_count=unmapped),rows=[dict(codigo=code,classificacao='1.1.1.02.002',descricao='BANCO',saldo_atual=balance,analitica='SIM')])

def test_monthly_balances_from_real_closings_only():
 rows=[record('01/07/2026','31/07/2026',1,balance='600.00'),record('01/08/2026','31/08/2026',1,balance='800.00')]
 r=series_from_audits(rows)
 assert r['status']=='OK'
 assert r['periods']==['2026-07','2026-08']
 assert r['accounts'][0]['balances']=={'2026-07':'600.00','2026-08':'800.00'}

def test_multi_month_balancete_not_assumed_monthly():
 r=series_from_audits([record('01/01/2026','31/08/2026',8)])
 assert not r['periods'] and r['skipped']

def test_reject_partial_and_unmapped():
 r=series_from_audits([record('01/07/2026','31/07/2026',1,complete=False),record('01/08/2026','31/08/2026',1,unmapped=2)])
 assert len(r['skipped'])==2
 assert not r['accounts']

def test_scope_conflict_explicit():
 r=series_from_audits([record('01/07/2026','31/07/2026',1),record('01/08/2026','31/08/2026',1,scope='INDIVIDUAL')])
 assert r['status']=='ESCOPO_MISTO' and not r['periods']

def test_no_interpolation_for_missing_month():
 r=series_from_audits([record('01/06/2026','30/06/2026',1),record('01/08/2026','31/08/2026',1)])
 assert r['periods']==['2026-06','2026-08']
 assert '2026-07' not in r['periods']
