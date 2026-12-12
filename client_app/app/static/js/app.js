(function ($) {
  "use strict";

  let employeeLeaves = [];

  const csrfToken = () => $("meta[name='csrf-token']").attr("content");
  const stateChanging = (method) => !["GET", "HEAD", "OPTIONS"].includes(method.toUpperCase());

  function apiCall(method, url, data, extra) {
    const options = {
      method,
      url,
      dataType: "json",
      ...(extra || {}),
    };
    if (data !== undefined) {
      options.contentType = "application/json; charset=utf-8";
      options.data = JSON.stringify(data);
    }
    if (stateChanging(method)) {
      options.headers = { ...(options.headers || {}), "X-CSRFToken": csrfToken() };
    }
    return $.ajax(options).fail(function (xhr) {
      if (xhr.status === 401 && xhr.responseJSON && xhr.responseJSON.login_required) {
        window.location.replace("/login");
      }
    });
  }

  function showMessage(selector, message, kind) {
    $(selector).removeClass("notice-success notice-error").addClass(`notice-${kind}`).text(message).prop("hidden", false);
  }

  function clearMessage(selector) {
    $(selector).prop("hidden", true).text("");
  }

  function setBusy($button, busy) {
    $button.prop("disabled", busy);
    $button.find(".button-label").prop("hidden", busy);
    $button.find(".button-spinner").prop("hidden", !busy);
  }

  function errorMessage(xhr) {
    return (xhr.responseJSON && xhr.responseJSON.error) || "The request could not be completed. Please try again.";
  }

  function renderStatus(status) {
    const className = { Pending: "pending", Approved: "approved", Rejected: "rejected" }[status] || "pending";
    return $("<span>").addClass(`status-badge status-${className}`).text(status || "Unknown");
  }

  function addTextCell($row, value, className) {
    const $cell = $("<td>").text(value || "-");
    if (className) $cell.addClass(className);
    $row.append($cell);
  }

  function showToday() {
    const element = document.getElementById("today-label");
    if (element) {
      element.textContent = new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date());
    }
  }

  function setupLogin() {
    if (new URLSearchParams(window.location.search).get("registered") === "1") {
      showMessage("#login-message", "Account created. Please sign in.", "success");
    }
    $("#login-form").on("submit", function (event) {
      event.preventDefault();
      const $button = $(this).find("button[type='submit']");
      if ($button.prop("disabled")) return;
      clearMessage("#login-message");
      setBusy($button, true);
      apiCall("POST", "/client-api/login", {
        email: $("#email").val(),
        password: $("#password").val(),
      }).done(function (result) {
        window.location.assign(result.user.role === "Admin" ? "/admin" : "/dashboard");
      }).fail(function (xhr) {
        showMessage("#login-message", errorMessage(xhr), "error");
      }).always(function () {
        setBusy($button, false);
      });
    });
  }

  function setupSignup() {
    $("#signup-form").on("submit", function (event) {
      event.preventDefault();
      const $button = $(this).find("button[type='submit']");
      if ($button.prop("disabled")) return;
      clearMessage("#signup-message");
      if ($("#signup-password").val() !== $("#confirm-password").val()) {
        showMessage("#signup-message", "Passwords do not match.", "error");
        return;
      }
      setBusy($button, true);
      apiCall("POST", "/client-api/signup", {
        full_name: $("#full-name").val(),
        email: $("#signup-email").val(),
        password: $("#signup-password").val(),
      }).done(function () {
        window.location.assign("/login?registered=1");
      }).fail(function (xhr) {
        showMessage("#signup-message", errorMessage(xhr), "error");
      }).always(function () {
        setBusy($button, false);
      });
    });
  }

  function setupInitialAccounts() {
    $("#setup-form").on("submit", function (event) {
      event.preventDefault();
      const $button = $(this).find("button[type='submit']");
      if ($button.prop("disabled")) return;
      clearMessage("#setup-message");
      if ($("#admin-password").val() !== $("#admin-confirm-password").val() || $("#employee-password").val() !== $("#employee-confirm-password").val()) {
        showMessage("#setup-message", "Passwords do not match.", "error");
        return;
      }
      setBusy($button, true);
      apiCall("POST", "/client-api/setup", {
        admin: { full_name: $("#admin-name").val(), email: $("#admin-email").val(), password: $("#admin-password").val() },
        employee: { full_name: $("#employee-name").val(), email: $("#employee-email").val(), password: $("#employee-password").val() },
      }).done(function () {
        window.location.assign("/login?setup=1");
      }).fail(function (xhr) {
        showMessage("#setup-message", errorMessage(xhr), "error");
      }).always(function () {
        setBusy($button, false);
      });
    });
  }

  function renderEmployeeLeaves(leaves) {
    employeeLeaves = leaves;
    const $body = $("#employee-leaves").empty();
    leaves.forEach(function (leave) {
      const $row = $("<tr>");
      addTextCell($row, `${leave.start_date} to ${leave.end_date}`, "date-cell");
      addTextCell($row, leave.leave_type);
      addTextCell($row, leave.reason);
      $row.append($("<td>").append(renderStatus(leave.status)));
      addTextCell($row, leave.admin_comment);
      const $actions = $("<td>");
      if (leave.status === "Pending") {
        $actions.append($("<button type='button' class='button button-quiet button-small' data-action='edit'>").text("Edit").attr("data-id", leave.id));
        $actions.append($("<button type='button' class='button button-reject button-small' data-action='cancel'>").text("Cancel").attr("data-id", leave.id));
      }
      $row.append($actions);
      $body.append($row);
    });
    $("#employee-empty").prop("hidden", leaves.length !== 0);
    $("#count-total").text(leaves.length);
    $("#count-pending").text(leaves.filter((item) => item.status === "Pending").length);
    $("#count-approved").text(leaves.filter((item) => item.status === "Approved").length);
    $("#count-rejected").text(leaves.filter((item) => item.status === "Rejected").length);
  }

  function loadEmployeeLeaves() {
    $("#leaves-loading").prop("hidden", false);
    apiCall("GET", "/client-api/leaves").done(function (result) {
      renderEmployeeLeaves(result.leaves || []);
    }).fail(function (xhr) {
      showMessage("#employee-message", errorMessage(xhr), "error");
    }).always(function () {
      $("#leaves-loading").prop("hidden", true);
    });
  }

  function setupEmployee() {
    apiCall("GET", "/client-api/leaves").done(function (result) {
      renderEmployeeLeaves(result.leaves || []);
    }).fail(function (xhr) {
      showMessage("#employee-message", errorMessage(xhr), "error");
    }).always(function () {
      $("#leaves-loading").prop("hidden", true);
    });
    $("#leaves-loading").prop("hidden", false);
    $("#refresh-employee").on("click", loadEmployeeLeaves);

    $("#leave-form").on("submit", function (event) {
      event.preventDefault();
      const $form = $(this);
      const $button = $form.find("button[type='submit']");
      if ($button.prop("disabled")) return;
      clearMessage("#employee-message");
      const payload = Object.fromEntries(new FormData(this).entries());
      setBusy($button, true);
      apiCall("POST", "/client-api/leaves", payload).done(function () {
        $form[0].reset();
        showMessage("#employee-message", "Your leave request was submitted.", "success");
        loadEmployeeLeaves();
      }).fail(function (xhr) {
        showMessage("#employee-message", errorMessage(xhr), "error");
      }).always(function () {
        setBusy($button, false);
      });
    });

    $("#employee-leaves").on("click", "[data-action='cancel']", function () {
      const leaveId = Number($(this).attr("data-id"));
      if (!window.confirm("Cancel this pending leave request?")) return;
      const $button = $(this).prop("disabled", true);
      apiCall("DELETE", `/client-api/leaves/${leaveId}`).done(function () {
        showMessage("#employee-message", "The request was cancelled.", "success");
        loadEmployeeLeaves();
      }).fail(function (xhr) {
        showMessage("#employee-message", errorMessage(xhr), "error");
        $button.prop("disabled", false);
      });
    });

    $("#employee-leaves").on("click", "[data-action='edit']", function () {
      const leave = employeeLeaves.find((item) => item.id === Number($(this).attr("data-id")));
      if (!leave) return;
      $("#edit-id").val(leave.id);
      $("#edit-type").val(leave.leave_type);
      $("#edit-start").val(leave.start_date);
      $("#edit-end").val(leave.end_date);
      $("#edit-reason").val(leave.reason);
      document.getElementById("edit-dialog").showModal();
    });

    $("#close-edit, #cancel-edit").on("click", function () {
      document.getElementById("edit-dialog").close();
    });
    $("#edit-form").on("submit", function (event) {
      event.preventDefault();
      const $button = $(this).find("button[type='submit']");
      const leaveId = Number($("#edit-id").val());
      const payload = {
        leave_type: $("#edit-type").val(),
        start_date: $("#edit-start").val(),
        end_date: $("#edit-end").val(),
        reason: $("#edit-reason").val(),
      };
      setBusy($button, true);
      apiCall("PATCH", `/client-api/leaves/${leaveId}`, payload).done(function () {
        document.getElementById("edit-dialog").close();
        showMessage("#employee-message", "Your changes were saved.", "success");
        loadEmployeeLeaves();
      }).fail(function (xhr) {
        showMessage("#employee-message", errorMessage(xhr), "error");
      }).always(function () {
        setBusy($button, false);
      });
    });
  }

  function renderAdminLeaves(leaves) {
    const $body = $("#admin-leaves").empty();
    leaves.forEach(function (leave) {
      const $row = $("<tr>");
      const $person = $("<span class='admin-person'>").text(leave.employee_name || "Employee");
      $person.append($("<small>").text(`ID ${leave.employee_id}`));
      $row.append($("<td>").append($person));
      addTextCell($row, `${leave.start_date} to ${leave.end_date}`, "date-cell");
      addTextCell($row, leave.leave_type);
      addTextCell($row, leave.reason);
      $row.append($("<td>").append(renderStatus(leave.status)));
      const $commentCell = $("<td>");
      if (leave.status === "Pending") {
        $commentCell.append($("<input class='admin-comment' type='text' maxlength='2000' aria-label='Optional administrator comment'>").val(leave.admin_comment || ""));
      } else {
        $commentCell.text(leave.admin_comment || "-");
      }
      $row.append($commentCell);
      const $decision = $("<td>");
      if (leave.status === "Pending") {
        $decision.append($("<div class='row-actions'>")
          .append($("<button type='button' class='button button-approve button-small' data-decision='Approved'>").text("Approve").attr("data-id", leave.id))
          .append($("<button type='button' class='button button-reject button-small' data-decision='Rejected'>").text("Reject").attr("data-id", leave.id)));
      }
      $row.append($decision);
      $body.append($row);
    });
    $("#admin-empty").prop("hidden", leaves.length !== 0);
  }

  function loadAdminLeaves() {
    const params = {};
    if ($("#filter-status").val()) params.status = $("#filter-status").val();
    if ($("#filter-employee").val()) params.employee_id = $("#filter-employee").val();
    if ($("#filter-start").val()) params.start_date = $("#filter-start").val();
    if ($("#filter-end").val()) params.end_date = $("#filter-end").val();
    $("#admin-loading").prop("hidden", false);
    apiCall("GET", "/client-api/leaves", undefined, { data: params }).done(function (result) {
      renderAdminLeaves(result.leaves || []);
    }).fail(function (xhr) {
      showMessage("#admin-message", errorMessage(xhr), "error");
    }).always(function () {
      $("#admin-loading").prop("hidden", true);
    });
  }

  function setupAdmin() {
    loadAdminLeaves();
    $("#apply-filters, #refresh-admin").on("click", loadAdminLeaves);
    $("#clear-filters").on("click", function () {
      $("#filter-status, #filter-employee, #filter-start, #filter-end").val("");
      loadAdminLeaves();
    });
    $("#admin-leaves").on("click", "[data-decision]", function () {
      const $button = $(this);
      if ($button.prop("disabled")) return;
      const leaveId = Number($button.attr("data-id"));
      const status = $button.attr("data-decision");
      const comment = $button.closest("tr").find(".admin-comment").val();
      $button.prop("disabled", true);
      apiCall("PATCH", `/client-api/leaves/${leaveId}/decision`, {
        status,
        admin_comment: comment || "",
      }).done(function () {
        showMessage("#admin-message", `Request ${status.toLowerCase()}.`, "success");
        loadAdminLeaves();
      }).fail(function (xhr) {
        showMessage("#admin-message", errorMessage(xhr), "error");
        $button.prop("disabled", false);
      });
    });
  }

  $(function () {
    showToday();
    setupLogin();
    setupSignup();
    setupInitialAccounts();
    if ($("main[data-view='employee']").length) setupEmployee();
    if ($("main[data-view='admin']").length) setupAdmin();
    $(".js-logout").on("click", function () {
      apiCall("POST", "/client-api/logout").always(function () {
        window.location.replace("/login");
      });
    });
  });
})(jQuery);