import './styles.css';

const app = document.querySelector('#app');

app.innerHTML = `
  <main class="bootstrap">
    <section class="card">
      <span class="eyebrow">RADAR CONTÁBIL 360</span>
      <h1>Base de desenvolvimento preparada para o Codex.</h1>
      <p>
        O código de produção será migrado incrementalmente para esta estrutura.
        Consulte AGENTS.md e a pasta docs antes de alterar regras contábeis.
      </p>
      <div class="rules">
        <strong>Balancete</strong> = análise principal
        <strong>Comparativo</strong> = histórico e conciliação
      </div>
    </section>
  </main>
`;
