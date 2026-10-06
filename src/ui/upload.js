import { parseReport, ReportError } from '../core/parser/report.js';

export async function loadReportFile(file, kind) {
  if (!file || !/\.(csv|xls|xlsx)$/i.test(file.name)) throw new ReportError('Escolha um arquivo CSV, XLS ou XLSX.');
  if (!file.size) throw new ReportError('O arquivo está vazio. Escolha um relatório com dados.');
  if (file.size > 20 * 1024 * 1024) throw new ReportError('O arquivo excede 20 MB. Exporte um relatório menor.');
  let bytes;
  try { bytes = await file.arrayBuffer(); }
  catch { throw new ReportError('Não foi possível ler o arquivo. Tente selecioná-lo novamente.'); }
  return parseReport(bytes, { kind, filename: file.name });
}
