/**
 * Converte mensagens técnicas (ex.: stack/Call log do Playwright) em avisos
 * legíveis para o operador na interface, preservando mensagens de negócio.
 */
export function formatUserFriendlyError(rawMessage) {
  if (!rawMessage || typeof rawMessage !== 'string') return ''

  const text = rawMessage.trim()
  const lower = text.toLowerCase()

  // Remove blocos técnicos longos ("Call log: ...") se vierem anexados a uma mensagem legível
  const withoutCallLog = text.split(/\n?\s*Call log:/i)[0].trim()

  const isPlaywrightTechnical =
    lower.includes('locator.') ||
    lower.includes('strict mode violation') ||
    lower.includes('waiting for locator(') ||
    lower.includes('resolved to ') ||
    lower.includes('call log:') ||
    lower.includes('traceback') ||
    lower.includes('targetclosederror') ||
    lower.includes('net::err_')

  if (!isPlaywrightTechnical) {
    return withoutCallLog
  }

  if (lower.includes('strict mode violation') || lower.includes('resolved to ')) {
    return 'Erro interno ao identificar os campos da tela no portal. Tente reprocessar o item ou acione o suporte.'
  }

  if (lower.includes('dados_agencias_id')) {
    return 'A tela de Conhecimento não carregou corretamente no portal (campo Agência indisponível).'
  }

  if (lower.includes('dados_dtfimviagem') || lower.includes('fase 5') || lower.includes('emitir contrato')) {
    return 'O portal demorou para abrir a tela de Contrato de Frete (Fase 5). Tente reprocessar o item.'
  }

  if (lower.includes('timeout')) {
    return 'O portal demorou além do esperado para responder nesta etapa. Tente reprocessar o item.'
  }

  if (lower.includes('net::err_') || lower.includes('targetclosederror')) {
    return 'Instabilidade momentânea na conexão com o portal durante o processamento. Tente novamente.'
  }

  return 'Falha técnica inesperada ao interagir com a tela do portal. Tente reprocessar o item ou acione o suporte.'
}
