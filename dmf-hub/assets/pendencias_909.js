/* Revisão do Razão 909 e exportação das substituições para o Domínio. */
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const norma = s => String(s ?? '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR');
  const data = s => s.split('-').reverse().join('/');
  const valor = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
  const porPagina = 50;

  function ligar({ getEmpresa, api, toast, palavrasHistorico, gruposPorChave, acct, popClose, editarPartes }) {
    const $ = id => document.getElementById('pend909' + id);
    const tela = $('Tela'), atalho = document.getElementById('btnPend909');
    $('CampoLote').innerHTML = acct('pend909Conta', '', 'Conta que substitui a 909', {
      dados: { 'acct-909': '' }, placeholder: 'Código ou nome da conta'
    });
    const selecionados = new Set(), abertos = new Set(), sugestoes = new Map();
    const rascunhos = new Map(), contasGrupos = new Map();
    let cid, lote, modelo, contas, pagina, visiveis = [], blocos = [], ocupado = false, consulta = 0;
    let filtro = '', lado = '', vista = 'grupos';
    const url = () => '/api/v11/company/' + encodeURIComponent(cid) + '/motor/pendencias-909';
    const caminho = () => url() + '/' + encodeURIComponent(lote);
    const status = (texto, erro = false) => {
      $('Status').textContent = texto;
      $('Status').className = 'small ' + (erro ? 'err' : 'muted');
    };
    const preencher = (id, opcoes) => {
      $(id).replaceChildren(...opcoes.map(([v, texto]) => new Option(texto, v)));
    };
    async function listar(id) {
      const token = ++consulta;
      const r = await api(url());
      if (token !== consulta) return;
      preencher('Lote', r.lotes.length ? r.lotes.map(l => [l.id, l.arquivo + ' · ' + data(l.inicio) + ' a ' + data(l.fim)])
        : [['', 'Nenhum Razão importado']]);
      $('Lote').disabled = !r.lotes.length;
      const escolha = r.lotes.some(l => l.id === id) ? id : r.lotes[0]?.id;
      if (escolha) {
        $('Lote').value = escolha;
        await abrir(escolha);
      } else {
        lote = '';
        status('Importe o Razão da conta 909 da empresa selecionada.');
      }
    }
    async function abrir(id, manterMes) {
      if (!id) return;
      const token = ++consulta;
      $('Revisao').hidden = true;
      const r = await api(url() + '/' + encodeURIComponent(id));
      if (token !== consulta) return;
      lote = id;
      modelo = r;
      contas = new Map(r.contas.map(c => [c.codigo, c.nome]));
      const meses = [...new Set(r.movimentos.map(x => x.data.slice(0, 7)))].sort().reverse();
      const contras = [...new Set(r.movimentos.map(x => x.contrapartida).filter(Boolean))].sort((a,b) => +a - +b);
      preencher('Mes', [['', 'Todas as competências'], ...meses.map(m => [m, m.slice(5) + '/' + m.slice(0, 4)])]);
      $('Mes').value = meses.includes(manterMes) ? manterMes : '';
      preencher('Banco', [['', 'Todas'], ...contras.map(c => [c, c + (contas.has(c) ? ' · ' + contas.get(c) : '')])]);
      $('Busca').value = '';
      $('Mes').disabled = $('Banco').disabled = false;
      filtro = lado = '';
      abertos.clear();
      rascunhos.clear();
      contasGrupos.clear();

      atualizarSugestoes();
      reiniciarLista();
      $('Resumo').hidden = false;
      $('Revisao').hidden = false;
      status(r.movimentos.length + ' movimentos importados. Totais da 909 conferidos.');
    }
    function chave909(x) {
      const historico = x.historico.replace(/\s*-?\s*OFX\s+\S+\s*$/i, '').replace(/\s+\d{2}\/\d{2}\s*$/, '');
      const canal = /^(?:PAGTO ELETRON(?:ICO)? COBRANCA|PAGAMENTO DE BOLETO|TRANSF CC PARA CC|PIX QR CODE DINAMICO|PIX ENVIADO|PIX RECEBIDO|TRANSFERENCIA PIX)\b/i;
      const comprador = historico.replace(canal, '').replace(/^\s*(?:(?:DES|REM)\s*:\s*|-\s*)/i, '').replace(/^\s*[\d./-]{6,}\s*/, '');
      const palavras = palavrasHistorico({ description: comprador });
      // Canal sem favorecido identificável fica sozinho. Números de referência do OFX não identificam a natureza.
      if (canal.test(historico) && palavras.length < 2) return ['linha:' + x.id, historico || x.historico];
      const nome = palavras.slice(0, canal.test(historico) ? 4 : 3).join(' ') || comprador || x.historico;
      return [JSON.stringify([x.contrapartida, x.lado, nome]), nome];
    }

    function reiniciarLista() {
      pagina = 0;
      limparSelecao();
      contasGrupos.clear();
      renderizar();
    }

    const dividido = x => Array.isArray(x.partes) && x.partes.length > 0;
    const classificado = x => Boolean(x.destino) || dividido(x);
    const ficaNa909 = x => Number(x.destino) === 909 || (x.partes || []).some(p => Number(p.conta) === 909);
    function podeClassificar(x) { return !x.bloqueio && contas.has(x.contrapartida); }
    function contaLote(codigo = '') {
      $('Conta').value = codigo;
      $('CampoLote').querySelector('[data-acct-for]').textContent = contas.get(codigo) || '';
    }
    function limparSelecao() { selecionados.clear(); contaLote(); }
    const qtd = n => n.toLocaleString('pt-BR');
    const soma = itens => itens.reduce((s, x) => s + Math.round(Number(x.valor) * 100), 0) / 100;

    function estadoSelecao(el, linhas) {
      const aptas = linhas.filter(podeClassificar);
      const marcadas = aptas.filter(x => selecionados.has(x.id)).length;
      el.disabled = ocupado || !aptas.length;
      el.checked = !!aptas.length && marcadas === aptas.length;
      el.indeterminate = marcadas > 0 && marcadas < aptas.length;
    }

    function atualizarAcoes() {
      estadoSelecao($('Todos'), visiveis);
      $('Linhas').querySelectorAll('[data-grupo]').forEach(c => estadoSelecao(c, blocos[Number(c.dataset.grupo)].items));
      $('Acao').hidden = !selecionados.size;
      $('Selecionados').textContent = qtd(selecionados.size) + (selecionados.size === 1 ? ' selecionado' : ' selecionados');
      $('Aplicar').disabled = ocupado || !selecionados.size;
      $('Limpar').disabled = ocupado || ![...selecionados].some(i => classificado(modelo.movimentos[i]));
      $('Desmarcar').disabled = ocupado;
    }

    function contaHtml(c) {
      return `<b class="num">${esc(c || '—')}</b><small>${esc(c === '909' ? 'Pendências' : contas.get(c))}</small>`;
    }

    function campoConta(atributo, id, rotulo, codigo = '') {
      return acct('pend909-' + atributo + '-' + id, codigo || '', '', {
        aria: rotulo, placeholder: 'Conta', disabled: ocupado,
        dados: { 'acct-909': '', 'conta-inline': '', [atributo.slice(5)]: id }
      });
    }

    function linha(x, grupo) {
      const erro = x.bloqueio || (!contas.has(x.contrapartida) ? 'Contrapartida ausente do plano analítico' : '');
      const rotulo = `Conta de ${x.lado === 'D' ? 'débito' : 'crédito'} do lançamento ${x.numero}`;
      const alvo = dividido(x) ? `<b>${x.partes.length} partes</b><small>${esc([...new Set(x.partes.map(p => p.conta))].join(' · '))}</small>` : x.destino ? contaHtml(x.destino) : erro ? '—' : campoConta('data-conta-linha', x.id, rotulo, rascunhos.get(x.id));
      const fixa = contaHtml(x.contrapartida);
      return `<tr class="${grupo ? 'g-child ' : ''}${classificado(x) ? 'is-done' : ''}">
        <td class="sel"><input type="checkbox" data-linha="${x.id}" aria-label="Selecionar lançamento ${esc(x.numero)}"${selecionados.has(x.id) ? ' checked' : ''}${erro || ocupado ? ' disabled' : ''}></td>
        <td class="d">${data(x.data)}<small class="muted">nº ${esc(x.numero)}</small></td>
        <td class="desc">${esc(x.historico)}</td>
        <td class="acc">${x.lado === 'D' ? alvo : fixa}</td><td class="acc">${x.lado === 'C' ? alvo : fixa}</td>
        <td class="v num">${valor.format(x.valor)}</td>
        <td class="why">${erro ? `<small class="err">${esc(erro)}</small>` : ficaNa909(x) ? `<span class="tag warn">${dividido(x) ? 'Parte na 909' : 'Mantido na 909'}</span>` : classificado(x) ? '<span class="tag ok">Classificado</span>' : '<span class="tag warn">Pendente</span>'}</td>
        <td class="act">${erro ? '' : `
          ${dividido(x) ? '' : `<button type="button" class="btn ghost small" data-editar="${x.id}">${x.destino ? 'Alterar' : 'Classificar'}</button>`}
          <button type="button" class="btn ghost small" data-desmembrar="${x.id}">${dividido(x) ? 'Ver/editar partes' : 'Desmembrar'}</button>`}</td>
      </tr>`;
    }

    function grupoHtml(g, i) {
      if (g.items.length === 1) return linha(g.items[0], false);
      const x = g.items[0], aberto = abertos.has(g.key), classificados = g.items.filter(classificado).length;
      const faltam = g.items.filter(y => !classificado(y) && podeClassificar(y));
      const sugestao = sugestoes.get(g.key);
      const destinos = new Set(g.items.map(y => dividido(y) ? '' : y.destino).filter(Boolean));
      const destino = faltam.length ? campoConta('data-conta-grupo', i, 'Conta dos pendentes do grupo ' + g.label, contasGrupos.get(g.key))
        : g.items.some(dividido) ? '<small>Desmembramentos</small>' : destinos.size > 1 ? '<small>Contas variadas</small>' : contaHtml(destinos.values().next().value);
      const conta = x.lado === 'D' ? `<td class="acc">${destino}</td><td class="acc">${contaHtml(x.contrapartida)}</td>` :
        `<td class="acc">${contaHtml(x.contrapartida)}</td><td class="acc">${destino}</td>`;
      return `<tr class="g-row${classificados === g.items.length ? ' is-done' : ''}">
        <td class="sel"><input type="checkbox" data-grupo="${i}" aria-label="Selecionar grupo ${esc(g.label)}"></td>
        <td class="g-tog"><button class="tog" type="button" data-abrir="${i}" aria-expanded="${aberto}" aria-label="${aberto ? 'Recolher' : 'Abrir'} grupo ${esc(g.label)}">${aberto ? '▾' : '▸'}</button></td>
        <td class="desc"><b>${esc(g.label)}</b><small>${g.items.length} movimentos · ${x.lado === 'D' ? 'Débito na 909' : 'Crédito na 909'}</small></td>
        ${conta}<td class="v num">${valor.format(soma(g.items))}</td>
        <td class="g-st"><span class="g-prog" aria-hidden="true"><i style="width:${100 * classificados / g.items.length}%"></i></span><small>${classificados} de ${g.items.length} classificados</small>
          ${faltam.length && sugestao ? `<small>Conta usada no grupo: ${esc(sugestao)} · ${esc(contas.get(sugestao))}</small>` : ''}</td>
        <td class="act">${faltam.length ? `<button type="button" class="btn ghost small" data-classgrupo="${i}">Classificar ${faltam.length}</button>` : ''}</td>
      </tr>${aberto ? g.items.map(y => linha(y, true)).join('') : ''}`;
    }

    function renderizar() {
      if ($('Linhas').contains(document.activeElement)) popClose();
      const mes = $('Mes').value, banco = $('Banco').value, busca = norma($('Busca').value.trim());
      const recorte = modelo.movimentos.filter(x => (!mes || x.data.startsWith(mes)) && (!banco || banco === x.contrapartida));
      const nClass = recorte.filter(classificado).length;
      const impedidos = recorte.filter(x => !podeClassificar(x)).length;
      const pendentes = recorte.length - nClass;
      const na909 = recorte.filter(ficaNa909).length;
      const indicadores = [['Movimentos', qtd(recorte.length)], ['Classificados', qtd(nClass)],
        ['Pendentes', qtd(pendentes)], ['Total a débito na 909', valor.format(soma(recorte.filter(x => x.lado === 'D')))],
        ['Total a crédito na 909', valor.format(soma(recorte.filter(x => x.lado === 'C')))]];
      $('Resumo').innerHTML = indicadores.map(([lab, num]) => `<div class="ledger-cell"><span class="ledger-label">${lab}</span><strong class="num">${num}</strong></div>`).join('');
      const exportaveis = modelo.movimentos.filter(x => classificado(x) && x.data.startsWith(mes));
      $('Exportar').disabled = ocupado || !exportaveis.length;
      $('Exportar').title = exportaveis.length ? 'Inclui os lançamentos classificados de todas as contrapartidas no período' : 'Nenhum lançamento classificado no período';
      $('Exportar').textContent = exportaveis.length ? 'Baixar TXT e lista (' + qtd(exportaveis.length) + ')' : 'Baixar TXT e lista';
      const filtros = [['', 'Todos', recorte.length], ['pendente','Pendentes', pendentes], ['classificado','Classificados', nClass]];
      $('Filtros').innerHTML = filtros.map(([k, label, n]) => `<button type="button" class="chip${filtro === k ? ' on' : ''}" data-filtro="${k}" aria-pressed="${filtro === k}">${label} <span class="num">${qtd(n)}</span></button>`).join('');
      $('Lados').querySelectorAll('[data-lado]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lado === lado)));
      $('Vistas').querySelectorAll('[data-vista]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.vista === vista)));
      const filtrados = recorte.filter(x => (!lado || x.lado === lado)
        && (!filtro || (filtro === 'classificado') === classificado(x))
        && norma([x.historico, x.numero, x.valor, valor.format(x.valor)].join(' ')).includes(busca));
      const agrupado = vista === 'grupos';
      const grupos = agrupado ? gruposPorChave(filtrados, chave909) : [];
      grupos.sort((a,b) => b.items.length - a.items.length || soma(b.items) - soma(a.items));
      const total = agrupado ? grupos.length : filtrados.length;
      pagina = Math.min(pagina, Math.max(0, Math.ceil(total / porPagina) - 1));
      const inicio = pagina * porPagina;
      blocos = grupos.slice(inicio, inicio + porPagina);
      visiveis = agrupado ? blocos.flatMap(g => g.items) : filtrados.slice(inicio, inicio + porPagina);
      $('Contagem').textContent = qtd(filtrados.length) + ' movimentos'
        + (agrupado ? ' · ' + qtd(grupos.filter(g => g.items.length > 1).length) + ' grupos de históricos parecidos' : '')
        + (na909 ? ' · ' + qtd(na909) + ' mantidos total ou parcialmente na 909 neste recorte' : '')
        + (impedidos ? ' · ' + impedidos + ' aguardam conferência' : '');
      $('Linhas').innerHTML = (agrupado ? blocos.map(grupoHtml) : visiveis.map(x => linha(x, false))).join('')
        || '<tr><td colspan="8" class="empty-state">Nenhum movimento neste recorte.</td></tr>';
      $('Pagina').textContent = total ? `${inicio + 1}–${Math.min(inicio + porPagina,total)} de ${total}` : '';
      $('Anterior').disabled = !pagina;
      $('Proxima').disabled = inicio + porPagina >= total;
      $('Abrir').hidden = $('Recolher').hidden = !agrupado;
      $('Abrir').disabled = !blocos.some(g => g.items.length > 1 && !abertos.has(g.key));
      $('Recolher').disabled = !abertos.size;
      atualizarAcoes();
    }

    function atualizarSugestoes() {
      sugestoes.clear();
      for (const g of gruposPorChave(modelo.movimentos, chave909)) {
        const usadas = new Set(g.items.map(x => x.destino).filter(c => c && Number(c) !== 909 && contas.has(c)));
        if (usadas.size === 1) sugestoes.set(g.key, usadas.values().next().value);
      }
    }

    async function executar(acao) {
      if (ocupado) return;
      ocupado = true;
      $('Importar').disabled = true;
      const loteEstavaDesabilitado = $('Lote').disabled;
      $('Lote').disabled = true;
      for (const id of ['Aplicar', 'Limpar', 'Exportar']) $(id).disabled = true;
      try { await acao(); }
      catch (e) {
        if (e.status === 409 && lote && modelo && !$('Revisao').hidden) {
          try { await abrir(lote, $('Mes').value); } catch (_) {}
        }
        status(e.message, true);
        toast(e.message, true);
        return false;
      } finally {
        ocupado = false;
        $('Importar').disabled = false;
        $('Lote').disabled = !$('Lote').value && loteEstavaDesabilitado;
        if (modelo && !$('Revisao').hidden) renderizar();
      }
      return true;
    }
    function mudarTela(abrir) {
      if (!abrir) popClose();
      tela.hidden = !abrir;
      tela.closest('main').classList.toggle('em-pend909', abrir);
      atalho.closest('.topbar').classList.toggle('em-pend909', abrir);
      atalho.textContent = abrir ? 'Voltar aos bancos' : 'Pendências 909';
      atalho.setAttribute('aria-pressed', String(abrir));
      if (abrir) $('Titulo').focus(); else atalho.focus();
      window.scrollTo(0, 0);
    }
    atalho.onclick = () => {
      if (!tela.hidden) { mudarTela(false); return; }
      if (!getEmpresa() || ocupado) return;
      cid = getEmpresa();
      modelo = null;
      lote = '';
      $('Revisao').hidden = $('Resumo').hidden = true;
      $('Mes').disabled = $('Banco').disabled = $('Exportar').disabled = true;
      status('Carregando arquivos da empresa…');
      mudarTela(true);
      executar(() => listar());
    };
    document.getElementById('company').addEventListener('change', () => {
      if (!tela.hidden) mudarTela(false);
    });
    $('Lote').onchange = () => executar(() => abrir($('Lote').value));
    $('Importar').onclick = () => $('Arquivo').click();
    $('Arquivo').onchange = () => {
      const file = $('Arquivo').files[0];
      $('Arquivo').value = '';
      if (!file) return;
      executar(async () => {
        status('Lendo o PDF e conferindo os totais da conta 909…');
        const form = new FormData();
        form.append('file', file);
        const r = await api(url(), { method: 'POST', body: form });
        await listar(r.id);
      });
    };
    for (const id of ['Mes', 'Banco', 'Busca']) $(id).addEventListener(id === 'Busca' ? 'input' : 'change', reiniciarLista);
    $('Filtros').onclick = e => {
      const b = e.target.closest('[data-filtro]');
      if (!b) return;
      filtro = b.dataset.filtro;
      reiniciarLista();
      [...$('Filtros').children].find(el => el.dataset.filtro === filtro)?.focus();
    };
    $('Lados').onclick = e => {
      const b = e.target.closest('[data-lado]');
      if (b) { lado = b.dataset.lado; reiniciarLista(); }
    };
    $('Vistas').onclick = e => {
      const b = e.target.closest('[data-vista]');
      if (b) { vista = b.dataset.vista; reiniciarLista(); }
    };
    $('Anterior').onclick = () => { pagina--; renderizar(); };
    $('Proxima').onclick = () => { pagina++; renderizar(); };
    $('Abrir').onclick = () => { for (const g of blocos) abertos.add(g.key); renderizar(); };
    $('Recolher').onclick = () => { abertos.clear(); renderizar(); };
    $('Desmarcar').onclick = () => { limparSelecao(); renderizar(); };
    const marcar = (itens, ativa) => {
      for (const x of itens.filter(podeClassificar)) {
        if (ativa) selecionados.add(x.id); else selecionados.delete(x.id);
      }
    };
    $('Linhas').onchange = e => {
      if (ocupado) return;
      const c = e.target;
      if (c.matches('[data-grupo]')) {
        marcar(blocos[Number(c.dataset.grupo)].items, c.checked);
        $('Linhas').querySelectorAll('[data-linha]').forEach(b => { b.checked = selecionados.has(Number(b.dataset.linha)); });
      } else if (c.matches('[data-linha]')) {
        marcar([modelo.movimentos[Number(c.dataset.linha)]], c.checked);
      }
      atualizarAcoes();
    };
    $('Todos').onchange = () => { marcar(visiveis, $('Todos').checked); renderizar(); };
    $('Linhas').onclick = e => {
      if (ocupado) return;
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.abrir != null) {
        const i = Number(b.dataset.abrir), g = blocos[i];
        if (abertos.has(g.key)) abertos.delete(g.key); else abertos.add(g.key);
        renderizar();
        $('Linhas').querySelector(`[data-abrir="${i}"]`)?.focus({ preventScroll: true });
      } else if (b.dataset.desmembrar != null) {
        desmembrar(modelo.movimentos[Number(b.dataset.desmembrar)]);
      } else if (b.dataset.classgrupo != null) {
        const campo = $('Linhas').querySelector(`[data-conta-grupo="${b.dataset.classgrupo}"]`);
        if (campo.value.trim()) salvarCampo(campo);
        else campo.focus({ preventScroll: true });
      } else if (b.dataset.editar != null) {
        const x = modelo.movimentos[Number(b.dataset.editar)];
        if (!x.destino) {
          const campo = $('Linhas').querySelector(`[data-conta-linha="${x.id}"]`);
          if (campo.value.trim()) salvarCampo(campo);
          else campo.focus({ preventScroll: true });
          return;
        }
        limparSelecao();
        marcar([x], true);
        contaLote(x.destino);
        renderizar();
        $('Conta').focus({ preventScroll: true });
      }
    };
    function desmembrar(x) {
      if (!podeClassificar(x)) return;
      editarPartes({
        alvo: Math.round(Number(x.valor) * 100),
        base: dividido(x) ? x.partes : [{ conta: x.destino, valor: x.valor }, { conta: '', valor: '' }],
        titulo: 'Desmembrar pendência 909',
        resumo: `${data(x.data)} · nº ${esc(x.numero)} · ${esc(x.historico)} · <b>${valor.format(x.valor)}</b><br>
          Contrapartida fixa no ${x.lado === 'D' ? 'crédito' : 'débito'}: ${esc(x.contrapartida)} · ${esc(contas.get(x.contrapartida))}.`,
        fixa: x.contrapartida,
        salvar: async partes => {
          const r = await api(caminho() + '/classificar', { method: 'POST', json: { ids: [x.id], partes, revisao: modelo.revisao } });
          modelo.revisao = r.revisao;
          x.destino = '';
          x.partes = partes;
          rascunhos.delete(x.id);
          selecionados.delete(x.id);
          atualizarSugestoes();
        },
        depois: partes => {
          renderizar();
          toast(`Desmembramento salvo em ${partes.length} partes.`);
          $('Linhas').querySelector(`[data-desmembrar="${x.id}"]`)?.focus({ preventScroll: true });
        }
      });
    }
    const aplicar = (conta, ids = [...selecionados]) => executar(async () => {
      if (conta && ids.some(i => dividido(modelo.movimentos[i]))) throw new Error('Desmarque os lançamentos já desmembrados ou use Ver/editar partes.');
      const r = await api(caminho() + '/classificar', { method: 'POST', json: { ids, conta, revisao: modelo.revisao } });
      modelo.revisao = r.revisao;
      for (const i of ids) {
        modelo.movimentos[i].destino = conta;
        modelo.movimentos[i].partes = [];
        rascunhos.delete(i);
        selecionados.delete(i);
      }
      if (!selecionados.size) contaLote();
      atualizarSugestoes();
      status(ids.length + (conta ? ' movimento(s) classificado(s).' : ' movimento(s) voltaram para pendente.'));
    });

    function guardarCampo(e) {
      const campo = e.target;
      if (!campo.matches('[data-conta-inline]')) return;
      campo.setCustomValidity('');
      if (campo.dataset.contaLinha != null) rascunhos.set(Number(campo.dataset.contaLinha), campo.value);
      else contasGrupos.set(blocos[Number(campo.dataset.contaGrupo)].key, campo.value);
    }
    $('Linhas').addEventListener('input', guardarCampo);
    $('Linhas').addEventListener('acct:pick', guardarCampo);
    $('Linhas').onkeydown = e => {
      if (e.key !== 'Enter' || e.isComposing || !e.target.matches('[data-conta-inline]')) return;
      e.preventDefault();
      salvarCampo(e.target);
    };

    async function salvarCampo(campo) {
      if (ocupado) return;
      popClose();
      const grupo = campo.dataset.contaGrupo == null ? null : blocos[Number(campo.dataset.contaGrupo)];
      const ids = grupo ? grupo.items.filter(x => !x.destino && podeClassificar(x)).map(x => x.id) : [Number(campo.dataset.contaLinha)];
      const conta = campo.value.trim().split(' · ')[0];
      if (!contas.has(conta) || ids.some(i => Number(modelo.movimentos[i].contrapartida) === Number(conta))) {
        campo.setCustomValidity('Informe uma conta analítica diferente da contrapartida original.');
        campo.reportValidity();
        return;
      }
      const campos = [...$('Linhas').querySelectorAll('[data-conta-inline]')];
      const proximo = campos.slice(campos.indexOf(campo) + 1).find(el => grupo
        ? el.dataset.contaGrupo != null : el.dataset.contaLinha != null);
      const seguinte = proximo?.getAttribute(grupo ? 'data-conta-grupo' : 'data-conta-linha');
      const chaveSeguinte = grupo && seguinte != null ? blocos[Number(seguinte)].key : '';
      const salvo = await aplicar(conta, ids);
      if (salvo && grupo) contasGrupos.delete(grupo.key);
      const alvo = salvo ? seguinte : (grupo ? campo.dataset.contaGrupo : campo.dataset.contaLinha);
      const idx = salvo && grupo && chaveSeguinte ? blocos.findIndex(g => g.key === chaveSeguinte) : alvo;
      if (idx != null && idx !== -1) {
        $('Linhas').querySelector(`[${grupo ? 'data-conta-grupo' : 'data-conta-linha'}="${idx}"]`)?.focus();
      }
    }

    $('Acao').onsubmit = e => {
      e.preventDefault();
      const conta = $('Conta').value.trim().split(' · ')[0];
      if (!selecionados.size || ocupado) return;
      if (!contas.has(conta)) return status('Escolha uma conta analítica do plano.', true);
      aplicar(conta);
    };
    $('Limpar').onclick = () => aplicar('');
    $('Exportar').onclick = () => executar(async () => {
      const mes = $('Mes').value;
      const query = new URLSearchParams({ mes, revisao: modelo.revisao });
      const r = await fetch(caminho() + '/exportar?' + query, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        const erro = new Error(typeof body.detail === 'string' ? body.detail : 'Não foi possível gerar o TXT.');
        erro.status = r.status;
        throw erro;
      }
      const resource = URL.createObjectURL(await r.blob());
      const a = document.createElement('a');
      a.href = resource;
      a.download = r.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || 'PENDENCIAS_909_' + (mes || 'TODAS_COMPETENCIAS') + '.zip';
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(resource), 1000);
      status('Pacote gerado. Confira a lista de originais no Domínio antes de importar o TXT.');
    });
    function opcoes(inp, q, sugestoesDoPlano) {
      const linha = inp.dataset.contaLinha;
      const grupo = inp.dataset.contaGrupo;
      const imutaveis = inp.dataset.acct909Fixa ? [inp.dataset.acct909Fixa] : linha != null ? [modelo.movimentos[Number(linha)].contrapartida] :
        grupo != null ? [blocos[Number(grupo)].items[0].contrapartida] :
        [...selecionados].map(i => modelo.movimentos[i].contrapartida);
      const vetadas = new Set(imutaveis.map(Number));
      const validas = codigo => contas.has(codigo) && !vetadas.has(Number(codigo));
      const opcoes = sugestoesDoPlano.filter(a => validas(a.code));
      if (q && opcoes.length < 12) {
        const vistos = new Set(opcoes.map(a => a.code)), chave = norma(q);
        for (const [code, description] of contas) {
          if (opcoes.length >= 12) break;
          if (!vistos.has(code) && validas(code) && (code.includes(chave) || norma(description).includes(chave))) {
            opcoes.push({ code, description });
          }
        }
      }
      return opcoes;
    }
    return { opcoes };
  }

  window.SVPendencias909 = { ligar };
})();
