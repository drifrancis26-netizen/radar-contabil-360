/* DMF Hub — Início: o estado da empresa em uma frase, as ferramentas e a base de cadastro. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const mes = iso => { const m = /^(\d{4})-(\d{2})/.exec(iso || ''); return m ? `${MES[+m[2] - 1]} de ${m[1]}` : ''; };
  const br = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso || ''); };
  const cnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  function short(v) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    const a = Math.abs(v), s = v < 0 ? '−' : '';
    return s + 'R$ ' + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mil' : a.toLocaleString('pt-BR', { minimumFractionDigits: 2 }));
  }
  const get = path => fetch(path, { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  const remember = cid => { try { localStorage.setItem('dmf.cid', cid); localStorage.setItem('dmf.conciliar.cid', cid); localStorage.setItem('dmf_company_selected', cid); } catch (_) {} };
  const recall = () => { try { return localStorage.getItem('dmf_company_selected') || localStorage.getItem('dmf.cid') || ''; } catch (_) { return ''; } };

  async function boot() {
    await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' });
    if (window.DMF && window.DMF.cid) await load(window.DMF.cid);
  }

  async function load(cid) {
    remember(cid);
    const C = '/api/v3/company/' + enc(cid);
    const [info, imports, docs] = await Promise.all([get(C), get('/api/v9/company/' + enc(cid) + '/imports'), get('/api/v5/company/' + enc(cid) + '/documents')]);
    const plan = info && info.plan, banks = (info && info.banks) || [];
    const [cfg, radar] = plan ? await Promise.all([get('/api/v11/company/' + enc(cid) + '/motor/config'), get('/api/v12/company/' + enc(cid) + '/radar')]) : [null, null];
    const razao = await get('/api/v14/company/' + enc(cid) + '/razao');
    const co = info ? info.company : { name: '', cnpj: '' };
    $('title').textContent = co.name;
    $('coId').textContent = 'CNPJ ' + cnpj(co.cnpj);
    document.title = `${co.name} · DMF Hub`;

    const src = (imports && imports.sources) || {};
    const last = k => (src[k] || []).slice().sort((a, b) => String(b.end || '').localeCompare(String(a.end || '')))[0];
    const bank = last('bank'), fin = last('finance');
    const bal = radar && radar.balancete, cmp = radar && radar.comparativo;
    const lead = [];
    if (!plan) lead.push('Comece pelo <b>plano de contas da Domínio</b>: ele é a base de todas as ferramentas.');
    else {
      if (bank) lead.push(`Extrato de <b>${mes(bank.end)}</b> (${bank.count} movimentos)${fin ? ` e financeiro de <b>${mes(fin.end)}</b>` : ''} na conciliação.`);
      else lead.push('Nenhum extrato importado ainda.');
      if (bal || cmp) {
        const res = bal && bal.dre_ytd && bal.dre_ytd.resultado !== undefined ? Number(bal.dre_ytd.resultado) : null;
        lead.push(`No Radar, ${bal ? `Balancete de ${esc(bal.start)} a ${esc(bal.end)}` : ''}${bal && cmp ? ' e ' : ''}${cmp ? `Comparativo de ${mes(cmp.periods[0] + '-01')} a ${mes(cmp.periods[cmp.periods.length - 1] + '-01')}` : ''}${res !== null ? `, com resultado de <b>${short(res)}</b> no período` : ''}.`);
      } else lead.push('O Radar espera o Balancete e o Comparativo de Movimento.');
    }
    $('lead').innerHTML = lead.join(' ');

    const state = (k, html) => { const e = document.querySelector(`[data-state="${k}"]`); if (e) e.innerHTML = html; };
    state('conc', bank ? `<span class="dot ok"></span><b>${esc(mes(bank.end))}</b> · ${esc(bank.bank_name || '')}` : `<span class="dot wait"></span>Importar o extrato do mês`);
    const q = '?c=' + enc(cid);
    ['tConc', 'tRazao', 'tRadar', 'tDemo'].forEach(id => { const a = $(id); if (a) a.href = a.getAttribute('href').split('?')[0] + q; });
    const tf = $('tFiscal'); if (tf) tf.href = '/workspace' + q + '#fiscal';
    const rz = (razao && razao.contas) || [];
    if (rz.length) {
      const it = rz.reduce((s, c) => s + c.lancamentos, 0), ok = rz.reduce((s, c) => s + c.conciliados, 0);
      state('razao', `<span class="dot ${ok === it ? 'ok' : 'wait'}"></span><b>${rz.length === 1 ? esc(rz[0].nome) : rz.length + ' contas'}</b> · ${it ? Math.round(ok / it * 100) : 0}% conciliado`);
    } else state('razao', `<span class="dot"></span>Importar o Razão de uma conta`);
    state('demo', bal ? `<span class="dot ok"></span>Balancete de <b>${esc(bal.start)}</b> a <b>${esc(bal.end)}</b>` : `<span class="dot wait"></span>Importar um Balancete`);
    state('radar', bal || cmp ? `<span class="dot ok"></span>${cmp ? `<b>${cmp.periods.length} meses</b> de movimento` : ''}${bal && cmp ? ' · ' : ''}${bal ? `balancete até <b>${esc(bal.end)}</b>` : ''}` : `<span class="dot wait"></span>Importar Balancete e Comparativo`);

    const p = cfg && cfg.params, fiscal = (cfg && cfg.fiscal) || [], code = cfg && cfg.export && cfg.export.dominio_company_code;
    const item = (ok, title, text, link, label) => `<li class="${ok ? 'ok' : ''}"><span class="ck">${ok ? '✓' : ''}</span><div><b>${esc(title)}</b><span>${text}</span></div>${link ? `<a href="${link}">${esc(label)}</a>` : '<span></span>'}</li>`;
    $('checks').innerHTML = [
      item(!!plan, 'Plano de contas', plan ? `${plan.count} contas · importado em ${br(String(plan.created_at).slice(0, 10))}` : 'PDF, CSV ou XLSX exportado da Domínio.', '/conciliar' + q, plan ? 'Atualizar' : 'Importar'),
      item(banks.length > 0, 'Contas bancárias', banks.length ? banks.map(b => esc(`${b.name} ${b.account_number || ''} → ${b.dominio_code}`)).join('<br>') : 'Banco e conta no plano (código reduzido).', '/conciliar' + q, banks.length ? 'Editar' : 'Cadastrar'),
      item(fiscal.length > 0, 'Notas da Domínio', fiscal.length ? `${fiscal.length} relatório(s) de Entradas/Saídas` : 'Entradas e Saídas: o motor reconhece clientes e fornecedores.', '/conciliar' + q, 'Importar'),
      item(!!(p && p.saved), 'Contrapartidas padrão', p && p.saved ? `Clientes ${esc(p.client_account || 'por conta')} · fornecedores ${esc(p.supplier_account || 'por conta')}` : 'Contas de clientes, fornecedores e transitória.', '/conciliar' + q, 'Definir'),
      item(!!code, 'Código na Domínio', code ? `Empresa ${esc(code)} no arquivo de importação` : 'Necessário para gerar o arquivo TXT.', '/conciliar' + q, code ? 'Alterar' : 'Informar'),
    ].join('');

    const KIND = { bank: 'Extrato', finance: 'Financeiro', plano: 'Plano de contas', plan: 'Plano de contas', balancete: 'Balancete', movimento: 'Comparativo' };
    const list = ((docs && docs.documents) || []).slice().sort((a, b) => String(b.created_at || b.imported_at || '').localeCompare(String(a.created_at || a.imported_at || ''))).slice(0, 12);
    $('docs').innerHTML = list.length ? `<table class="docs"><thead><tr><th>Arquivo</th><th>Tipo</th><th>Importado</th><th></th></tr></thead><tbody>${list.map(d => `<tr><td title="${esc(d.filename)}">${esc(String(d.filename || '').replace(/^[0-9a-f]{8}-/, ''))}</td><td class="k">${esc(KIND[d.kind] || d.kind)}</td><td class="d">${esc(br(String(d.created_at || d.imported_at || '').slice(0, 10)))}</td><td>${d.url ? `<a href="${esc(d.url)}">Baixar</a>` : ''}</td></tr>`).join('')}</tbody></table>`
      : '<div class="empty-docs">Nenhum documento importado para esta empresa.</div>';
  }
  boot();
})();
