import json
import requests
from odoo import fields, models, _
from odoo.exceptions import UserError

class PosOrder(models.Model):
    _inherit = "pos.order"

    def action_print_escpos(self):
        IrConfig = self.env["ir.config_parameter"].sudo()
        service_url = IrConfig.get_param("pos_escpos_proxy_free.service_url")
        token = IrConfig.get_param("pos_escpos_proxy_free.token") or ""
        default_printer = IrConfig.get_param("pos_escpos_proxy_free.printer_host") or ""

        if not service_url:
            raise UserError(_("Configura pos_escpos_proxy_free.service_url"))

        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        for order in self:
            currency_symbol = order.pricelist_id.currency_id.symbol or "€"
            header = {
                "title": order.company_id.name or "Odoo POS",
                "subtitle": order.company_id.partner_id.contact_address or "",
                "align": "center",
            }
            meta = {
                "Ticket": order.name,
                "Fecha": fields.Datetime.context_timestamp(self, order.date_order).strftime("%Y-%m-%d %H:%M"),
                "Cajero": order.user_id.name or "",
                "TPV": order.session_id.name or "",
            }
            items = [{
                "name": (l.full_product_name or l.product_id.display_name),
                "qty": l.qty,
                "price": l.price_unit,
                "total": l.price_subtotal_incl,
            } for l in order.lines]

            taxes = sum(l.price_subtotal_incl - l.price_subtotal for l in order.lines)
            totals = {
                "subtotal": sum(l.price_subtotal for l in order.lines),
                "tax": taxes,
                "total": order.amount_total,
                "paid": order.amount_paid,
                "change": max(order.amount_paid - order.amount_total, 0.0),
            }

            payload = {
                "printer_host": default_printer,  # o usa PRINTER_HOST en el contenedor Flask
                "currency": currency_symbol,
                "header": header,
                "order_meta": meta,
                "items": items,
                "totals": totals,
                "footer": {"text": _("¡Gracias por su compra!")},
                "cut": True,
                "open_drawer": False,
                "copies": 1,
            }

            try:
                resp = requests.post(service_url, headers=headers, data=json.dumps(payload), timeout=10)
                if resp.status_code >= 400:
                    raise UserError(_("Error de impresión: %s") % resp.text)
            except Exception as e:
                raise UserError(_("No se pudo conectar al servicio ESC/POS: %s") % e)

        return True
