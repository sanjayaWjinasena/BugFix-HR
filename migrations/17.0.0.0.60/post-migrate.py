"""Salary rules: renamed contract fields, and the current EPF / ETF formula everywhere.

1. Rules created before the Studio rename (BugFix-HR's own Workers Payroll rules,
   loaded with noupdate, and the Executive rules created in the database) still
   compute with the Studio field names (contract.x_studio_gbud_a, ...). Those fields
   are now BugFix-HR's plain fields, so the payslip fails with "'hr.contract' object
   has no attribute 'x_studio_...'". Every rule's condition and amount code gets the
   new names (FIELD_MAP).
2. Rules with the code of BugFix-HR's EPF 8% / EPF 12% / ETF 3% rules (in any
   structure, e.g. Executive) that do not count holiday overtime (input OT_HOLIDAY)
   get the module rule's formula: base = wage + Government Budget A + Government
   Budget L2 + holiday OT, as on production.

Each changed rule is logged with its old code. Running it again changes nothing.
"""

import logging
import re

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# Studio field on hr.contract -> BugFix-HR field (models/hr_contract.py)
FIELD_MAP = {
    "x_studio_ex_gratia": "ex_gratia",
    "x_studio_gbud_a": "gbud_a",
    "x_studio_gbud_l2": "gbud_l2",
    "x_studio_ot_hours": "ot_hours",
    "x_studio_ot_rate": "ot_rate",
    "x_studio_paye_tax_amount": "paye_tax_amount",
    "x_studio_production_incentive": "production_incentive",
    "x_studio_special_allowance": "special_allowance",
    "x_studio_standing_order_1": "standing_order_1",
    "x_studio_std_ord2": "std_ord2",
    "x_studio_travelling_allowance": "travelling_allowance",
}
CODE_FIELDS = ("condition_python", "amount_python_compute")
# BugFix-HR rules whose formula the same-code rules of other structures take over
FORMULA_RULES = ("workers_rule_epf_8", "workers_rule_epf_12", "workers_rule_etf_3")
HOLIDAY_OT_INPUT = "OT_HOLIDAY"

_OLD_NAME = re.compile(r"\b(" + "|".join(map(re.escape, FIELD_MAP)) + r")\b")
_STUDIO_NAME = re.compile(r"\bx_studio_\w+")


def _studio_names(rule):
    return sorted({n for f in CODE_FIELDS for n in _STUDIO_NAME.findall(rule[f] or "")})


def _rename_fields(rules):
    for rule in rules:
        vals = {}
        for fname in CODE_FIELDS:
            code = rule[fname] or ""
            new = _OLD_NAME.sub(lambda m: FIELD_MAP[m.group(1)], code)
            if new != code:
                vals[fname] = new
        if vals:
            _logger.info(
                "Salary rule %s (%s, %s): Studio field names replaced; old code %s",
                rule.id,
                rule.code,
                rule.struct_id.name,
                {f: rule[f] for f in vals},
            )
            rule.write(vals)
        left = _studio_names(rule)
        if left:
            _logger.warning(
                "Salary rule %s (%s, %s) still uses unknown Studio names %s: "
                "fix it by hand",
                rule.id,
                rule.code,
                rule.struct_id.name,
                left,
            )


def _align_formulas(env, rules):
    for xmlid in FORMULA_RULES:
        source = env.ref(f"BugFix-HR.{xmlid}", raise_if_not_found=False)
        if not source:
            _logger.warning(
                "Salary rule BugFix-HR.%s not found: formula not copied", xmlid
            )
            continue
        targets = rules.filtered(
            lambda r, s=source: (
                r != s
                and r.code == s.code
                and r.amount_select == "code"
                and HOLIDAY_OT_INPUT not in (r.amount_python_compute or "")
            )
        )
        for rule in targets:
            _logger.info(
                "Salary rule %s (%s, %s): formula of BugFix-HR.%s (holiday OT "
                "included); old code %r",
                rule.id,
                rule.code,
                rule.struct_id.name,
                xmlid,
                rule.amount_python_compute,
            )
            rule.amount_python_compute = source.amount_python_compute


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    rules = env["hr.salary.rule"].search([])
    _rename_fields(rules.filtered(_studio_names))
    _align_formulas(env, rules)
