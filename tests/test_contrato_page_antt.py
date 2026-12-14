from unittest.mock import MagicMock
import pytest
from backend.app.engine.pages.contrato_page import ContratoPage


def test_confirmar_frete_minimo_antt_sucesso_check():
    mock_page = MagicMock()
    mock_locator = MagicMock()
    mock_page.locator.return_value = mock_locator
    mock_locator.is_visible.return_value = True

    page_obj = ContratoPage(mock_page)
    page_obj._confirmar_frete_minimo_antt("123456", delay_step=0.0)

    mock_locator.check.assert_called_once_with(timeout=2500, force=True)
    mock_page.evaluate.assert_not_called()


def test_confirmar_frete_minimo_antt_fallback_js_quando_check_falha():
    mock_page = MagicMock()
    mock_locator = MagicMock()
    mock_page.locator.return_value = mock_locator
    mock_locator.is_visible.return_value = True
    mock_locator.check.side_effect = Exception("Element not clickable / timeout")

    page_obj = ContratoPage(mock_page)
    # Não deve levantar exceção!
    page_obj._confirmar_frete_minimo_antt("123456", delay_step=0.0)

    mock_locator.check.assert_called_once_with(timeout=2500, force=True)
    mock_page.evaluate.assert_called_once()


def test_confirmar_frete_minimo_antt_quando_invisivel():
    mock_page = MagicMock()
    mock_locator = MagicMock()
    mock_page.locator.return_value = mock_locator
    mock_locator.is_visible.return_value = False

    page_obj = ContratoPage(mock_page)
    page_obj._confirmar_frete_minimo_antt("123456", delay_step=0.0)

    mock_locator.check.assert_not_called()
    mock_page.evaluate.assert_not_called()


def test_configurar_destinatario_contrato_com_popup_interceptor():
    mock_page = MagicMock()
    mock_btn = MagicMock()
    # Primeiro click falha (interceptado por popup), segundo click (force) funciona
    mock_btn.click.side_effect = [Exception("intercepted by ui-widget-overlay"), None]

    mock_dest_sel = MagicMock()
    mock_dest_sel.select_option.return_value = None

    def locator_side_effect(sel):
        if "botaoPesquisa" in sel:
            return mock_btn
        if "dados_enderecoDestinatarioContrato_id" in sel:
            return mock_dest_sel
        return MagicMock()

    mock_page.locator.side_effect = locator_side_effect

    from backend.app.domain.models import ItemContrato
    item = MagicMock(spec=ItemContrato)
    item.nro_cotacao = "1361611"

    page_obj = ContratoPage(mock_page)
    page_obj._configurar_destinatario_contrato(item, delay_step=0.0)

    # Verificou que tentou clicar duas vezes (primeira normal, segunda com force=True)
    assert mock_btn.click.call_count == 2
    mock_dest_sel.select_option.assert_called_once()


def test_configurar_remetente_viagem_extra_seleciona_opcao_correspondente():
    mock_page = MagicMock()
    mock_input = MagicMock()
    mock_btn = MagicMock()
    mock_rem_sel = MagicMock()

    opt_other = MagicMock()
    opt_other.get_attribute.return_value = "111"
    opt_other.inner_text.return_value = "7027 - OUTRO ENDERECO"

    opt_match = MagicMock()
    opt_match.get_attribute.return_value = "222"
    opt_match.inner_text.return_value = "7027 - TAM VITORIA - FRETE EXTRA - FERNANDO FERRARI"

    mock_rem_sel.locator.return_value.all.return_value = [opt_other, opt_match]

    def locator_side_effect(sel):
        if "pesquisa_dados_enderecoRemetenteContrato_id" in sel:
            return mock_input
        if "botaoPesquisa_dados_enderecoRemetenteContrato_id" in sel:
            return mock_btn
        if "dados_enderecoRemetenteContrato_id" in sel:
            return mock_rem_sel
        return MagicMock()

    mock_page.locator.side_effect = locator_side_effect

    from backend.app.domain.models import ItemContrato
    item = MagicMock(spec=ItemContrato)
    item.nro_cotacao = "231145002"
    item.remetente = "7027 - TAM VITORIA - FRETE EXTRA"

    logs = []
    page_obj = ContratoPage(mock_page, log_callback=lambda msg, lvl="INFO": logs.append((lvl, msg)))
    page_obj._configurar_remetente_viagem_extra(item, delay_step=0.0)

    mock_input.fill.assert_called_once_with("7027")
    mock_btn.click.assert_called_once_with(timeout=2500)
    mock_rem_sel.select_option.assert_called_once_with(value="222")
    assert any(lvl == "DEBUG" and "Remetente do contrato selecionado" in msg for lvl, msg in logs)


def test_configurar_remetente_viagem_extra_registra_aviso_quando_sem_opcoes():
    mock_page = MagicMock()
    mock_rem_sel = MagicMock()

    opt_empty = MagicMock()
    opt_empty.get_attribute.return_value = ""
    opt_empty.inner_text.return_value = "Nenhum registro encontrado!"
    mock_rem_sel.locator.return_value.all.return_value = [opt_empty]

    def locator_side_effect(sel):
        if "dados_enderecoRemetenteContrato_id" in sel:
            return mock_rem_sel
        return MagicMock()

    mock_page.locator.side_effect = locator_side_effect

    from backend.app.domain.models import ItemContrato
    item = MagicMock(spec=ItemContrato)
    item.nro_cotacao = "231145002"
    item.remetente = "7027 - TAM VITORIA - FRETE EXTRA"

    logs = []
    page_obj = ContratoPage(mock_page, log_callback=lambda msg, lvl="INFO": logs.append((lvl, msg)))
    page_obj._configurar_remetente_viagem_extra(item, delay_step=0.0)

    mock_rem_sel.select_option.assert_not_called()
    assert any(lvl == "AVISO" and "Nenhuma opção de Remetente encontrada" in msg for lvl, msg in logs)


def test_configurar_ncm_com_popup_interceptor():
    mock_page = MagicMock()
    mock_input = MagicMock()
    mock_btn = MagicMock()
    mock_btn.click.side_effect = [Exception("intercepted by dialogo_distancia_km"), None]
    mock_ncm_sel = MagicMock()

    def locator_side_effect(sel):
        if "pesquisa_dados_ncm" in sel:
            return mock_input
        if "botaoPesquisa_dados_ncm" in sel:
            return mock_btn
        if "dados_ncm" in sel:
            return mock_ncm_sel
        return MagicMock()

    mock_page.locator.side_effect = locator_side_effect

    from backend.app.domain.models import ItemContrato
    item = MagicMock(spec=ItemContrato)
    item.nro_cotacao = "231145002"

    strategy = MagicMock()
    strategy.get_ncm_pesquisa.return_value = "vinho"
    strategy.get_ncm_valor.return_value = "2204."

    page_obj = ContratoPage(mock_page)
    page_obj._configurar_ncm(item, strategy, delay_step=0.0)

    mock_input.fill.assert_called_once_with("vinho")
    assert mock_btn.click.call_count == 2
    mock_ncm_sel.select_option.assert_called_once_with(value="2204.")

