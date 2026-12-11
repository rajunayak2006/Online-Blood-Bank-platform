/* ============================================================================
   LifePulse Online Blood Bank Platform - Client-Side Scripts & Charts
   ============================================================================ */

document.addEventListener("DOMContentLoaded", () => {
    initScrollReveal();
    initAutoDismissAlerts();
    initFormValidation();
    initRegistrationRoleToggle();
    initLoginDemoButtons();
    initContactDonorModal();
    initTableSearchFilters();
    initCharts();
});

function initScrollReveal() {
    const items = document.querySelectorAll(".reveal-up");
    if (!items.length) return;

    if (!("IntersectionObserver" in window)) {
        items.forEach((el) => el.classList.add("is-visible"));
        return;
    }

    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("is-visible");
                    observer.unobserve(entry.target);
                }
            });
        },
        { threshold: 0.08 }
    );

    items.forEach((el) => observer.observe(el));
}

function initAutoDismissAlerts() {
    const alerts = document.querySelectorAll(".alert.auto-dismiss");
    alerts.forEach((alertEl) => {
        setTimeout(() => {
            if (typeof bootstrap !== "undefined" && bootstrap.Alert) {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(alertEl);
                bsAlert.close();
            }
        }, 6000);
    });
}

function initFormValidation() {
    const forms = document.querySelectorAll(".needs-validation");
    forms.forEach((form) => {
        form.addEventListener("submit", (event) => {
            const passwordInput = form.querySelector("#regPassword");
            const confirmInput = form.querySelector("#regConfirmPassword");
            if (passwordInput && confirmInput) {
                if (passwordInput.value !== confirmInput.value) {
                    confirmInput.setCustomValidity("Passwords do not match.");
                } else {
                    confirmInput.setCustomValidity("");
                }
            }

            if (!form.checkValidity()) {
                event.preventDefault();
                event.stopPropagation();
            }
            form.classList.add("was-validated");
        });
    });

    const confirmField = document.querySelector("#regConfirmPassword");
    const pwdField = document.querySelector("#regPassword");
    if (confirmField && pwdField) {
        const syncMatch = () => {
            if (confirmField.value && pwdField.value !== confirmField.value) {
                confirmField.setCustomValidity("Passwords do not match.");
            } else {
                confirmField.setCustomValidity("");
            }
        };
        confirmField.addEventListener("input", syncMatch);
        pwdField.addEventListener("input", syncMatch);
    }
}

function initRegistrationRoleToggle() {
    const roleInput = document.getElementById("registerRoleInput");
    const donorFields = document.getElementById("donorSpecificFields");
    const patientFields = document.getElementById("patientSpecificFields");
    const roleButtons = document.querySelectorAll("[data-register-role]");

    if (!roleInput || !donorFields || !patientFields) return;

    const setFieldsEnabled = (container, enabled) => {
        container.style.display = enabled ? "block" : "none";
        container.querySelectorAll("input, select, textarea").forEach((el) => {
            el.disabled = !enabled;
        });
    };

    const applyRole = (role) => {
        const isDonor = role === "donor";
        roleInput.value = isDonor ? "donor" : "patient";
        setFieldsEnabled(donorFields, isDonor);
        setFieldsEnabled(patientFields, !isDonor);

        roleButtons.forEach((btn) => {
            btn.classList.toggle("active", btn.dataset.registerRole === roleInput.value);
        });
    };

    applyRole(roleInput.value || "donor");

    roleButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            applyRole(btn.dataset.registerRole);
        });
    });
}

function initLoginDemoButtons() {
    const demoButtons = document.querySelectorAll("[data-demo-email]");
    const emailInput = document.getElementById("loginEmail");
    const passwordInput = document.getElementById("loginPassword");
    const roleInput = document.getElementById("expectedRoleInput");
    const roleTabs = document.querySelectorAll("[data-login-role]");

    if (!emailInput || !passwordInput) return;

    roleTabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            roleTabs.forEach((t) => t.classList.remove("active"));
            tab.classList.add("active");
            if (roleInput) roleInput.value = tab.dataset.loginRole || "";
        });
    });

    demoButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            emailInput.value = btn.dataset.demoEmail || "";
            passwordInput.value = btn.dataset.demoPassword || "";
            const demoRole = btn.dataset.demoRole || "";
            if (roleInput) roleInput.value = demoRole;
            roleTabs.forEach((t) => {
                t.classList.toggle("active", t.dataset.loginRole === demoRole);
            });
            emailInput.focus();
        });
    });
}

function initContactDonorModal() {
    const modalEl = document.getElementById("contactDonorModal");
    if (!modalEl) return;

    modalEl.addEventListener("show.bs.modal", (event) => {
        const trigger = event.relatedTarget;
        if (!trigger) return;
        const donorId = trigger.dataset.donorId;
        const donorName = trigger.dataset.donorName;
        const bloodGroup = trigger.dataset.donorBlood;
        const location = trigger.dataset.donorLocation;

        const form = modalEl.querySelector("#contactDonorForm");
        const titleTarget = modalEl.querySelector("#modalDonorName");
        const badgeTarget = modalEl.querySelector("#modalDonorBadge");
        const subjectInput = modalEl.querySelector("#modalSubjectInput");

        if (form && donorId) {
            form.action = `/contact-donor/${donorId}`;
        }
        if (titleTarget) {
            titleTarget.textContent = `${donorName} (${location})`;
        }
        if (badgeTarget) {
            badgeTarget.textContent = bloodGroup;
        }
        if (subjectInput) {
            subjectInput.value = `Urgent ${bloodGroup} Blood Support Request`;
        }
    });
}

function initTableSearchFilters() {
    const filterInputs = document.querySelectorAll("[data-table-filter]");
    filterInputs.forEach((input) => {
        const tableId = input.dataset.tableFilter;
        const table = document.getElementById(tableId);
        if (!table) return;

        input.addEventListener("input", () => {
            const term = input.value.trim().toLowerCase();
            const rows = table.querySelectorAll("tbody tr");
            rows.forEach((row) => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(term) ? "" : "none";
            });
        });
    });
}

function initCharts() {
    if (typeof Chart === "undefined") return;

    // 1. Blood Availability Page Chart
    const availCanvas = document.getElementById("availabilityChart");
    if (availCanvas) {
        fetch("/api/availability")
            .then((res) => res.json())
            .then((data) => {
                const items = data.blood_groups || [];
                new Chart(availCanvas, {
                    type: "bar",
                    data: {
                        labels: items.map((i) => i.blood_group),
                        datasets: [
                            {
                                label: "Blood Bank Units",
                                data: items.map((i) => i.units_available),
                                backgroundColor: "rgba(200, 30, 30, 0.85)",
                                borderRadius: 8,
                            },
                            {
                                label: "Available Donors",
                                data: items.map((i) => i.available_donors),
                                backgroundColor: "rgba(55, 65, 81, 0.72)",
                                borderRadius: 8,
                            },
                        ],
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: "top" },
                        },
                        scales: {
                            y: { beginAtZero: true, ticks: { precision: 0 } },
                        },
                    },
                });
            })
            .catch(() => {});
    }

    // 2. Admin Dashboard Analytics Charts
    const adminBgCanvas = document.getElementById("adminBloodGroupChart");
    const adminMonthlyCanvas = document.getElementById("adminMonthlyDonationsChart");
    const adminReqCanvas = document.getElementById("adminRequestStatusChart");

    if (adminBgCanvas || adminMonthlyCanvas || adminReqCanvas) {
        fetch("/api/admin/stats")
            .then((res) => res.json())
            .then((data) => {
                const avail = data.availability || [];
                if (adminBgCanvas) {
                    new Chart(adminBgCanvas, {
                        type: "bar",
                        data: {
                            labels: avail.map((a) => a.blood_group),
                            datasets: [
                                {
                                    label: "Stock Units",
                                    data: avail.map((a) => a.units_available),
                                    backgroundColor: "rgba(200, 30, 30, 0.88)",
                                    borderRadius: 6,
                                },
                                {
                                    label: "Registered Donors",
                                    data: avail.map((a) => a.total_donors),
                                    backgroundColor: "rgba(107, 114, 128, 0.65)",
                                    borderRadius: 6,
                                },
                            ],
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
                        },
                    });
                }

                if (adminMonthlyCanvas) {
                    const monthly = data.monthly_donations || [];
                    new Chart(adminMonthlyCanvas, {
                        type: "line",
                        data: {
                            labels: monthly.map((m) => m.month_label),
                            datasets: [
                                {
                                    label: "Completed Donations",
                                    data: monthly.map((m) => m.donation_count),
                                    borderColor: "#C81E1E",
                                    backgroundColor: "rgba(200, 30, 30, 0.14)",
                                    tension: 0.35,
                                    fill: true,
                                    pointRadius: 5,
                                    pointBackgroundColor: "#991B1B",
                                },
                            ],
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
                        },
                    });
                }

                if (adminReqCanvas) {
                    const breakdown = data.request_breakdown || [];
                    const colorMap = {
                        Pending: "#F59E0B",
                        Accepted: "#3B82F6",
                        Fulfilled: "#10B981",
                        Rejected: "#EF4444",
                        Cancelled: "#9CA3AF",
                    };
                    new Chart(adminReqCanvas, {
                        type: "doughnut",
                        data: {
                            labels: breakdown.map((b) => b.status),
                            datasets: [
                                {
                                    data: breakdown.map((b) => b.total),
                                    backgroundColor: breakdown.map(
                                        (b) => colorMap[b.status] || "#6B7280"
                                    ),
                                    borderWidth: 2,
                                    borderColor: "#FFFFFF",
                                },
                            ],
                        },
                        options: {
                            responsive: true,
                            maintainAspectRatio: false,
                            plugins: { legend: { position: "bottom" } },
                        },
                    });
                }
            })
            .catch(() => {});
    }
}
