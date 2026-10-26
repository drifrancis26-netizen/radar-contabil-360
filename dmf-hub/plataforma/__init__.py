"""Saldovera — plataforma para vários escritórios (v3.0.0).

Arquitetura (um servidor, bancos separados):
- portal (este pacote): página comercial, login, convites, permissões, superadministrador, solicitações de
  demonstração, auditoria e indicadores. Banco CENTRAL mínimo: escritórios, identidades, vínculos, sessões, convites,
  auditoria — nenhum dado contábil.
- cada escritório roda o Saldovera de sempre (server.py) num PROCESSO PRÓPRIO, com pasta e banco SQLite próprios
  (<dados>/escritorios/<id>/dados), ouvindo só um socket Unix. O portal descobre o escritório pela sessão
  autenticada e encaminha a requisição ao processo dele; o navegador não escolhe o escritório.
"""
