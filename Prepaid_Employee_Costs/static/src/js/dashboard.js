/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";

export class PrepaidEmployeeCostsDashboard extends Component {
  static template = "IH_Prepaid_Employee_Costs.Dashboard";
  static props = ["*"];

  setup() {
    super.setup();
  }
}

registry
  .category("actions")
  .add("prepaid_employee_costs_dashboard", PrepaidEmployeeCostsDashboard);


