"""Business terms, protected scope and ranked PivotTable verification."""

import unittest
from decimal import Decimal
from types import SimpleNamespace as Obj
from xml.etree import ElementTree as ET

from micromanager_pptx.book_worker import NS, Hold, rank_spec, ranked_rows
from micromanager_pptx.governance import Export
from micromanager_pptx.workbook_gate import Probe, scoped_route
from micromanager_pptx.workbook_language import Review, interpret, learn_terms


def fixture(request="Would you please confirm our takings from the pivot table?"):
    caller = Obj(tenant="demo", department="sales")
    rule = Obj(
        label="Order value",
        unit="USD",
        add=["amount"],
        subtract=[],
        corroborate=None,
        divisor=1,
    )
    c = Obj(id="one", request=request, unit="USD", period="Q2", proposed="55")
    p = Obj(
        domain="Sales",
        rules={
            "sales": rule,
            "cost": Obj(**{**vars(rule), "label": "Supplier cost", "add": ["expense"]}),
        },
        period="Q2",
        claims=[c],
        share_questions=True,
    )
    probe = Probe(
        sheet="Orders",
        cell="D5",
        column="B",
        field="Sales",
        op="sum",
        pivot="OrderPivot",
    )
    scope = Obj(
        fields={"amount": probe, "expense": probe.model_copy(update={"cell": "D8"})},
        origins={"one": "pivot"},
    )
    reviews = [
        Review(
            tenant="demo",
            department="sales",
            reference=ref,
            domain="Sales",
            phrase="takings",
            unit="USD",
            label="Order value",
            origin="pivot",
            accepted=True,
        )
        for ref in ("alpha", "beta")
    ]
    export = Export(
        labels={"sales": "Order value", "cost": "Supplier cost"},
        questions={"one": "Approved text"},
    )
    ticket = Obj(
        plan=p,
        grant=Obj(vocabulary=learn_terms(p, scope, caller, reviews), export=export),
    )
    return ticket, scope, caller, reviews


class Business(unittest.TestCase):
    def test_reviewed_terms(self):
        t, s, _, _ = fixture()
        route = scoped_route(t, s, {})
        self.assertEqual(route.local, [("sales", "vocabulary")])
        self.assertIsNone(route.prompt)

    def test_veto_conflicts_and_scope(self):
        t, s, c, v = fixture()
        for attr, value in [
            ("reference", "alpha"),
            ("label", "Supplier cost"),
            ("unit", "EUR"),
            ("tenant", "another"),
            ("department", "new"),
            ("domain", "Other"),
            ("origin", "formula"),
            ("accepted", False),
        ]:
            with self.subTest(field=attr):
                self.assertEqual(
                    learn_terms(
                        t.plan, s, c, [v[0], v[1].model_copy(update={attr: value})]
                    ),
                    [],
                )
        for term in (
            "supplier cost",
            "gross excluding refunds",
            "this year",
            "net by site",
        ):
            self.assertEqual(
                learn_terms(
                    t.plan, s, c, [e.model_copy(update={"phrase": term}) for e in v]
                ),
                [],
            )

    def test_protected_conditions(self):
        for word in (
            "last quarter",
            "before tax",
            "in May",
            "for South",
            "from the formula",
            "above target",
            "in the top five",
            "in 2030",
            "for two stores",
            "if possible",
        ):
            t, s, _, _ = fixture("Could you check the takings " + word + "?")
            with self.subTest(word=word):
                route = scoped_route(t, s, {})
                self.assertIsNone(route.prompt)
                self.assertEqual(route.local[0][0], "hold")
                self.assertEqual(
                    route.evaluate({"amount": "55"}, "{}")[0]["status"], "review"
                )

    def test_filters_require_all_members(self):
        t, s, _, _ = fixture()
        s.fields["amount"] = Probe.model_validate(
            dict(
                s.fields["amount"].model_dump(),
                filters=[
                    {"field": "City", "column": "A", "members": ["Miami"]},
                    {"field": "Type", "column": "F", "members": ["Office"]},
                ],
            )
        )
        for text, expected in [
            ("Miami, Office", "sales"),
            ("Office, Miami", "sales"),
            ("Miami", "hold"),
            ("Miami, Mobile", "hold"),
            ("Miami, Miami", "hold"),
        ]:
            t.plan.claims[0].request = "Could you verify the takings for " + text + "?"
            self.assertEqual(scoped_route(t, s, {}).local[0][0], expected)

    def test_preposition_inside_signed_term(self):
        t, s, c, v = fixture("Can you verify units in storage?")
        t.grant.vocabulary = learn_terms(
            t.plan,
            s,
            c,
            [r.model_copy(update={"phrase": "units in storage"}) for r in v],
        )
        self.assertEqual(scoped_route(t, s, {}).local[0][0], "sales")
        t.plan.claims[0].request = "Can you verify units in storage in Texas?"
        self.assertEqual(scoped_route(t, s, {}).local[0][0], "hold")

    def test_rank_scope(self):
        t, s, _, _ = fixture()
        s.fields["amount"] = Probe.model_validate(
            dict(
                s.fields["amount"].model_dump(),
                rank={
                    "direction": "bottom",
                    "limit": 5,
                    "column": "C",
                    "field": "SKU",
                    "area": "C1:D6",
                },
            )
        )
        for qualifier, expected in [
            ("top five", "hold"),
            ("bottom five", "sales"),
            ("bottom ten", "hold"),
        ]:
            t.plan.claims[0].request = "Confirm the takings in the " + qualifier + "?"
            self.assertEqual(interpret(t, s, t.plan.claims[0])[0], expected)

    def test_export_is_separate(self):
        t, s, _, _ = fixture("What was the amount invoiced?")
        r = scoped_route(t, s, {})
        self.assertIn("Approved text", r.prompt)
        self.assertNotIn("invoiced", r.prompt)
        t.grant.export = None
        self.assertIsNone(scoped_route(t, s, {}).prompt)

    def test_mismatched_authority(self):
        for a, v in [("period", "Q1"), ("unit", "EUR")]:
            t, s, _, _ = fixture()
            setattr(t.plan.claims[0], a, v)
            self.assertEqual(scoped_route(t, s, {}).local[0][0], "hold")

    def test_unverified_transaction_state(self):
        for question in (
            "How much did we pay suppliers?",
            "Show me cash collected",
            "How much was disbursed?",
            "Could you check the payments?",
        ):
            t, s, _, _ = fixture(question)
            route = scoped_route(t, s, {})
            self.assertIsNone(route.prompt)
            self.assertEqual(
                route.evaluate({}, "{}")[0]["reason"], "transaction state unverified"
            )

    def test_currency_after_filter(self):
        from micromanager_pptx.book_worker import verify_currency

        values = ["USD", "EUR", "USD", None]
        verify_currency(values, [0, 2])
        for rows in ([0, 1, 2], [3], [0, 3]):
            with self.assertRaises(Hold):
                verify_currency(values, rows)

    def test_require_unambiguous_currency_binding(self):
        from micromanager_pptx.book_worker import currency_field

        cache = ET.fromstring(
            f'<cache xmlns="{NS[1:-1]}"><cacheFields><field name="Item"/><field name="Currency Code"/></cacheFields></cache>'
        )
        self.assertEqual(
            currency_field(cache, 2, "sum"), {"column": "C", "field": "Currency Code"}
        )
        self.assertIsNone(currency_field(cache, 2, "count"))
        cache[0][0].set("name", "Currency")
        with self.assertRaises(Hold):
            currency_field(cache, 2, "average")


class Ranking(unittest.TestCase):
    def rank(self, displayed, direction="top", mask=None):
        return ranked_rows(
            {"direction": direction, "limit": 2},
            list("AABCD"),
            list(map(Decimal, [5, 4, 7, 7, 3])),
            mask or range(5),
            "sum",
            [(k, Decimal(v)) for k, v in displayed],
        )

    def test_members_and_ties(self):
        self.assertEqual(self.rank([("B", 7), ("A", 9), ("C", 7)]), [7, 9, 7])
        self.assertEqual(self.rank([("D", 3), ("C", 7), ("B", 7)], "bottom"), [3, 7, 7])
        self.assertEqual(self.rank([("B", 7), ("C", 7)], mask=[2, 3, 4]), [7, 7])

    def test_damaged_or_incomplete(self):
        for data in [
            [("A", 9), ("C", 7)],
            [("A", 9), ("B", 7), ("C", 8)],
            [("D", 3), ("B", 7), ("C", 7)],
            [("A", 9), ("B", 7), ("B", 7)],
        ]:
            with self.assertRaises(Hold):
                self.rank(data)

    def test_unsupported_rank_modes(self):
        xml = f'<pivotTableDefinition xmlns="{NS[1:-1]}" rowGrandTotals="0"><location ref="A1:B3" firstDataCol="1" firstDataRow="1"/><rowFields><field x="0"/></rowFields><rowItems><i/><i/></rowItems><dataFields><dataField/></dataFields><filters><filter type="count" iMeasureFld="0" fld="0"><autoFilter><filterColumn colId="0"><top10 val="2"/></filterColumn></autoFilter></filter></filters></pivotTableDefinition>'
        cache = ET.fromstring(
            f'<cache xmlns="{NS[1:-1]}"><cacheFields><field name="Item"/></cacheFields></cache>'
        )
        self.assertEqual(rank_spec(ET.fromstring(xml), cache, 2)["column"], "B")
        for a, b in [
            ('val="2"', 'val="2" percent="1"'),
            ('val="2"', 'val="0"'),
            ('type="count"', 'type="date"'),
            ('iMeasureFld="0"', 'iMeasureFld="1"'),
        ]:
            with self.assertRaises(Hold):
                rank_spec(ET.fromstring(xml.replace(a, b)), cache, 2)
