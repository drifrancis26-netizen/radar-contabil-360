# Saldovera v3.0.165 — Empresas separadas por escritório

Base: v3.0.164.

- **Escritórios.** Em Empresas › Escritórios (ou "Separar por escritório" no rodapé), o administrador cria escritórios (ex.: DMF e um escritório parceiro) e escolhe o de cada empresa. Excluir um escritório não apaga empresa: elas voltam para "Sem escritório".
- **Lista de Empresas** com o filtro "Escritório". O filtro fica lembrado neste computador e vale também para os recortes por situação. Sem filtro, cada empresa mostra o nome do escritório.
- **Nova empresa** já pode nascer no escritório certo (vem marcado o escritório do filtro).
- **Usuários › Empresas**: botão "Marcar as de <escritório>" libera de uma vez todas as empresas de um escritório para a pessoa.
- **SIEG**: cada escritório pode ter a própria Chave API (cada um tem a sua conta no SIEG). Empresa sem escritório, ou escritório sem chave própria, usa a chave geral. Excluir o escritório apaga a chave dele.
- **Permissões** (modo servidor): o membro vê só os escritórios e as empresas liberadas a ele; criar, renomear, excluir e mudar empresa de escritório é do administrador.
- Testes: `integrated_tests/test_escritorios_v3165.py`, além da conferência de permissões e da tela com o servidor real.
