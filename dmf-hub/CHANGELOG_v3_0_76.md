# v3.0.76 — Saldovera Auditor (primeira implantação)

- Ambiente próprio em /auditor: marca "saldovera auditor", menu Trabalhos · Papéis de trabalho · Documentos ·
  Solicitações · Achados · Revisão, trilha com o trabalho em uso (por aba).
- Acesso: permissão individual auditor_acesso (aud_acessos). Na primeira execução é concedida só ao único administrador
  ativo; depois, administrador com acesso concede/retira por usuário (Trabalhos › Acessos). O portão do server.py barra
  com 404 toda rota, página, API, download, exportação e arquivo /assets/auditor* de quem não tem acesso (inclusive pelo
  endereço direto); cada rota confere de novo. O atalho "Auditor" na barra só aparece para quem tem acesso.
- Trabalho = cliente do Saldovera + data-base (+ comparativo) com o programa padrão do escritório (00.00 a 60.1).
- Fontes do Saldovera (balancete, razão, extratos, financeiro): o administrador escolhe; o Auditor guarda cópia congelada
  com origem, id, hash SHA-256 e data da versão. Reimportação no Saldovera = "versão nova disponível"; só atualiza se o
  administrador mandar; a versão anterior fica guardada e os papéis feitos com ela ficam marcados para gerar de novo
  (a versão antiga do papel continua no histórico).
- Papéis automáticos: 1.03 Materialidade (faixas por referencial, MG/PM/CT — confere com o papel do escritório),
  LEADs pelo balancete (atual × comparativo, variação, alerta acima do CT/PM), A.01 Conciliação bancária (balancete ×
  extrato pela conta contábil cadastrada). Exportação em Excel com cabeçalho do escritório e fontes usadas.
- Solicitações (status OK / EM ANÁLISE / NÃO CONFORME / N/A / PARC. RECEBIDA / PENDENTE, lista padrão), Achados (ajuste,
  reclassificação, controle, divulgação), Documentos (com hash), Revisão (pontos de revisão; preparado ≠ revisor; ponto
  aberto impede a revisão) e Histórico (quem, quando, antes e depois; só acrescenta).
- Dados do Saldovera só são lidos; registros da auditoria ficam em tabelas aud_* com histórico próprio.
- Testes: integrated_tests/test_auditor_v376.py (11) — os 5 cenários de homologação.
