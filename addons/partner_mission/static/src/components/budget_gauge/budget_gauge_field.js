import { Component, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { formatFloat, formatMonetary } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class MissionBudgetGaugeField extends Component {
    static template = "partner_mission.BudgetGaugeField";
    props = useProps({
        ...standardFieldProps,
    });

    setup() {
        this.state = proxy({
            mode: "days",
        });
    }

    get data() {
        return this.props.record.data;
    }

    get rate() {
        return Number(this.data[this.props.name] || 0);
    }

    get clampedRate() {
        return Math.max(0, Math.min(100, this.rate));
    }

    get statusKey() {
        if (this.rate > 100) {
            return "danger";
        }
        if (this.rate >= 80) {
            return "warning";
        }
        return "success";
    }

    get statusBadgeClass() {
        return `text-bg-${this.statusKey}`;
    }

    get barClass() {
        return `bg-${this.statusKey}`;
    }

    get rateLabel() {
        return `${formatFloat(this.rate, { digits: [false, 1] })} %`;
    }

    get currencyId() {
        const currency = this.data.currency_id;
        return Array.isArray(currency) ? currency[0] : currency?.id;
    }

    get summaryLabel() {
        if (this.state.mode === "amount") {
            const total = formatMonetary(this.data.amount_total || 0, {
                currencyId: this.currencyId,
            });
            const planned = formatMonetary(
                (this.data.budget_days || 0) * (this.data.daily_rate || 0),
                { currencyId: this.currencyId }
            );
            return `${total} HT / ${planned} vendu`;
        }
        const logged = formatFloat(this.data.logged_days || 0, { digits: [false, 2] });
        const budget = formatFloat(this.data.budget_days || 0, { digits: [false, 2] });
        return `${logged} / ${budget} j`;
    }

    get leftHint() {
        const billable = formatFloat(this.data.billable_days || 0, { digits: [false, 2] });
        return _t("Facturable : %s j", billable);
    }

    get rightHint() {
        const remaining = Number(this.data.remaining_days || 0);
        if (remaining < 0) {
            const overrun = formatFloat(Math.abs(remaining), { digits: [false, 2] });
            return _t("Dépassement : +%s j", overrun);
        }
        const left = formatFloat(remaining, { digits: [false, 2] });
        return _t("Reste : %s j", left);
    }

    toggleMode() {
        this.state.mode = this.state.mode === "days" ? "amount" : "days";
    }
}

export const missionBudgetGaugeField = {
    component: MissionBudgetGaugeField,
    displayName: _t("Jauge budget mission"),
    supportedTypes: ["float"],
    fieldDependencies: [
        { name: "budget_days", type: "float" },
        { name: "logged_days", type: "float" },
        { name: "billable_days", type: "float" },
        { name: "remaining_days", type: "float" },
        { name: "daily_rate", type: "monetary" },
        { name: "amount_total", type: "monetary" },
        { name: "currency_id", type: "many2one", relation: "res.currency" },
    ],
};

registry.category("fields").add("mission_budget_gauge", missionBudgetGaugeField);
