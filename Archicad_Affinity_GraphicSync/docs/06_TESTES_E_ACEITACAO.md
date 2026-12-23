# 06 — Plano de testes e aceitação

## 1. Identidade e Layouts

1. Criar dois Layouts Archicad diferentes (ex.: Planta Técnica e Planta Humanizada) e confirmar GUIDs distintos.
2. Renomear um Layout sem mudar GUID; a ligação deve manter-se.
3. Publicar apenas um Layout e confirmar seleção correta.
4. Alterar um Layout; o outro não deve ser marcado como changed.
5. Verificar que GUID do Publisher item não é assumido igual ao GUID do Layout.

## 2. Instâncias ligadas

1. Sincronizar Layout A para instância A1.
2. Duplicar A1 no Affinity para A2.
3. Confirmar que A1 e A2 apontam para o mesmo `source_layout_guid` e têm IDs de instância diferentes.
4. Alterar fill/visibilidade/texto em A2; confirmar que A1 não muda.
5. Alterar geometria no Archicad; sincronizar e confirmar atualização das duas.
6. Confirmar que override local em A2 permanece.
7. Apagar localmente um objeto em A2; confirmar tombstone apenas em A2.
8. Detach A2; confirmar A1 continua ligada.
9. Guardar, fechar e reabrir Affinity; confirmar IDs e ligações persistem.
10. Duplicar A1 com copiar/colar e com Ctrl+J; confirmar que o ID repetido é detetado e que nada é escrito antes de a cópia receber ID novo.
11. Usar Guardar Como e copiar o ficheiro no explorador; registar se `persistentUuid` se repete.

## 3. Parser e fidelidade

Comparar PDF de origem, cena JSON gerada e resultado Affinity. Testar texto sobre trama, cotas, fills, hatches, fontes, clipping, transparências, símbolos, imagens, linhas finas e ordem de pintura.

## 4. Preservação e segurança

- Vegetação, pessoas, sombras, texturas, diagramas e títulos manuais permanecem editáveis e inalterados.
- Backup recuperável antes de cada sync.
- Interromper processo a meio sem corromper documento/manifesto.
- Matching ambíguo não escreve.
- Repetir sync sem alterações não produz alterações, mesmo com o PDF republicado.
- Tombstones e overrides são por instância.

## 5. Gate de capacidade Affinity

O MVP de edição granular fica bloqueado até provar criar/identificar grupos, persistir IDs após reopen, substituir conteúdo, gerir z-order e manter overrides via SDK. Se não for possível, disponibilizar apenas modo PDF ligado/híbrido claramente identificado.

## 6. Critérios MVP

- 100% dos objetos manuais do conjunto de teste preservados.
- Nenhuma alteração parcial sem aviso.
- Nenhuma escala/origem alterada silenciosamente.
- Nenhuma ordem gráfica reordenada sem autorização.
- Backup/rollback verificados.
- Duas instâncias ligadas atualizam a partir da mesma origem e mantêm overrides independentes.
- Schema e manifestos de exemplo validados automaticamente.
