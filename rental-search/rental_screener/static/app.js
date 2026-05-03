(function () {
    "use strict";

    var debounceTimer = null;
    var DEBOUNCE_MS = 300;
    var currentPage = 1;

    function buildQueryString(page) {
        var params = new URLSearchParams();
        document.querySelectorAll(".weight-slider").forEach(function (slider) {
            params.set("w_" + slider.dataset.key, slider.value);
        });
        var budgetMin = document.getElementById("budget-min");
        var budgetMax = document.getElementById("budget-max");
        if (budgetMin && budgetMin.value) params.set("budget_min", budgetMin.value);
        if (budgetMax && budgetMax.value) params.set("budget_max", budgetMax.value);
        var included = [];
        document.querySelectorAll('input[name="include_state"]:checked').forEach(function (cb) {
            included.push(cb.value);
        });
        if (included.length > 0) params.set("include_states", included.join(","));
        // Min completeness
        var minComp = document.getElementById("min-completeness");
        if (minComp) params.set("min_completeness", minComp.value);
        // Hard filters
        var fMinScore = document.getElementById("f-min-score");
        if (fMinScore && fMinScore.value) params.set("f_min_score", fMinScore.value);
        var fMinRtp = document.getElementById("f-min-rtp");
        if (fMinRtp && fMinRtp.value) params.set("f_min_rtp", fMinRtp.value);
        var fMaxVac = document.getElementById("f-max-vacancy");
        if (fMaxVac && fMaxVac.value) params.set("f_max_vacancy", fMaxVac.value);
        // Market size
        var marketSize = document.getElementById("market-size");
        if (marketSize) params.set("market_size", marketSize.value);
        // Range slider overrides
        document.querySelectorAll(".range-slider.range-min").forEach(function (slider) {
            var key = slider.dataset.key;
            var def = parseFloat(slider.dataset.default);
            var val = parseFloat(slider.value);
            if (Math.abs(val - def) > 0.05) params.set("r_" + key + "_min", val);
        });
        document.querySelectorAll(".range-slider.range-max").forEach(function (slider) {
            var key = slider.dataset.key;
            var def = parseFloat(slider.dataset.default);
            var val = parseFloat(slider.value);
            if (Math.abs(val - def) > 0.05) params.set("r_" + key + "_max", val);
        });
        // Pagination
        params.set("page", page || currentPage);
        return params.toString();
    }

    /** Build a param string with just weight/range settings (no page/pagination) for cross-page links */
    function buildSettingsParams() {
        var params = new URLSearchParams();
        document.querySelectorAll(".weight-slider").forEach(function (slider) {
            params.set("w_" + slider.dataset.key, slider.value);
        });
        document.querySelectorAll(".range-slider.range-min").forEach(function (slider) {
            var key = slider.dataset.key;
            var def = parseFloat(slider.dataset.default);
            var val = parseFloat(slider.value);
            if (Math.abs(val - def) > 0.05) params.set("r_" + key + "_min", val);
        });
        document.querySelectorAll(".range-slider.range-max").forEach(function (slider) {
            var key = slider.dataset.key;
            var def = parseFloat(slider.dataset.default);
            var val = parseFloat(slider.value);
            if (Math.abs(val - def) > 0.05) params.set("r_" + key + "_max", val);
        });
        var budgetMin = document.getElementById("budget-min");
        var budgetMax = document.getElementById("budget-max");
        if (budgetMin && budgetMin.value) params.set("budget_min", budgetMin.value);
        if (budgetMax && budgetMax.value) params.set("budget_max", budgetMax.value);
        var minComp = document.getElementById("min-completeness");
        if (minComp) params.set("min_completeness", minComp.value);
        var included = [];
        document.querySelectorAll('input[name="include_state"]:checked').forEach(function (cb) {
            included.push(cb.value);
        });
        if (included.length > 0) params.set("include_states", included.join(","));
        // Hard filters
        var fMinScore = document.getElementById("f-min-score");
        if (fMinScore && fMinScore.value) params.set("f_min_score", fMinScore.value);
        var fMinRtp = document.getElementById("f-min-rtp");
        if (fMinRtp && fMinRtp.value) params.set("f_min_rtp", fMinRtp.value);
        var fMaxVac = document.getElementById("f-max-vacancy");
        if (fMaxVac && fMaxVac.value) params.set("f_max_vacancy", fMaxVac.value);
        var marketSize = document.getElementById("market-size");
        if (marketSize) params.set("market_size", marketSize.value);
        return params.toString();
    }

    /** Update the browser URL and map link to reflect current settings */
    function syncURL() {
        var settingsStr = buildSettingsParams();
        var newUrl = window.location.pathname + (settingsStr ? "?" + settingsStr : "");
        history.replaceState(null, "", newUrl);
        // Update map link if present
        var mapLink = document.getElementById("map-link");
        if (mapLink) mapLink.href = "/map?" + settingsStr;
    }

    /** Read URL params on page load and apply to sliders */
    function restoreFromURL() {
        var params = new URLSearchParams(window.location.search);
        // Weight sliders
        document.querySelectorAll(".weight-slider").forEach(function (slider) {
            var key = slider.dataset.key;
            var val = params.get("w_" + key);
            if (val !== null) {
                slider.value = val;
                var badge = document.getElementById("badge-" + key);
                if (badge) badge.textContent = "W: " + val;
            }
        });
        // Range sliders
        document.querySelectorAll(".range-slider.range-min").forEach(function (slider) {
            var val = params.get("r_" + slider.dataset.key + "_min");
            if (val !== null) slider.value = val;
        });
        document.querySelectorAll(".range-slider.range-max").forEach(function (slider) {
            var val = params.get("r_" + slider.dataset.key + "_max");
            if (val !== null) slider.value = val;
        });
        // Budget
        var budgetMin = document.getElementById("budget-min");
        var budgetMax = document.getElementById("budget-max");
        if (budgetMin && params.get("budget_min")) budgetMin.value = params.get("budget_min");
        if (budgetMax && params.get("budget_max")) budgetMax.value = params.get("budget_max");
        // Min completeness
        var minComp = document.getElementById("min-completeness");
        if (minComp && params.get("min_completeness")) minComp.value = params.get("min_completeness");
        // State inclusions
        if (params.get("include_states")) {
            var included = params.get("include_states").split(",");
            document.querySelectorAll('input[name="include_state"]').forEach(function (cb) {
                cb.checked = included.indexOf(cb.value) !== -1;
            });
            window.updateStateFilter && window.updateStateFilter();
        }
        // Hard filters
        var fMinScore = document.getElementById("f-min-score");
        if (fMinScore && params.get("f_min_score")) fMinScore.value = params.get("f_min_score");
        var fMinRtp = document.getElementById("f-min-rtp");
        if (fMinRtp && params.get("f_min_rtp")) fMinRtp.value = params.get("f_min_rtp");
        var fMaxVac = document.getElementById("f-max-vacancy");
        if (fMaxVac && params.get("f_max_vacancy")) fMaxVac.value = params.get("f_max_vacancy");
        // Market size
        var marketSize = document.getElementById("market-size");
        if (marketSize && params.get("market_size")) marketSize.value = params.get("market_size");
    }

    function triggerRescore(page) {
        currentPage = page || 1;
        syncURL();
        var url = "/api/scores?" + buildQueryString(currentPage);
        htmx.ajax("GET", url, { target: "#results-target", swap: "innerHTML" });
    }

    function debouncedRescore() {
        currentPage = 1; // Reset to page 1 on filter change
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(function() { triggerRescore(1); }, DEBOUNCE_MS);
    }

    // Expose changePage globally for pagination buttons
    window.changePage = function(page) {
        triggerRescore(page);
    };

    function initSliders() {
        document.querySelectorAll(".weight-slider").forEach(function (slider) {
            slider.addEventListener("input", function () {
                var badge = document.getElementById("badge-" + slider.dataset.key);
                if (badge) badge.textContent = "W: " + slider.value;
                debouncedRescore();
            });
        });
    }

    function initBudget() {
        ["budget-min", "budget-max"].forEach(function (id) {
            var input = document.getElementById(id);
            if (input) input.addEventListener("input", debouncedRescore);
        });
    }

    // Expose globally for inline onclick in state dropdown
    window.updateStateFilter = function() {
        var count = document.querySelectorAll('input[name="include_state"]:checked').length;
        var label = document.getElementById("state-include-label");
        if (label) label.textContent = count + " states";
        triggerRescore(1);
    };

    function initStateFilter() {
        // Close dropdown when clicking outside
        document.addEventListener("click", function(e) {
            var dropdown = document.getElementById("state-include-dropdown");
            var btn = document.getElementById("state-include-btn");
            if (dropdown && btn && !dropdown.contains(e.target) && !btn.contains(e.target)) {
                dropdown.style.display = "none";
            }
        });
        // Toggle dropdown
        var btn = document.getElementById("state-include-btn");
        if (btn) {
            btn.addEventListener("click", function(e) {
                e.stopPropagation();
                var dropdown = document.getElementById("state-include-dropdown");
                var isVisible = dropdown.style.display !== "none";
                dropdown.style.display = isVisible ? "none" : "block";
            });
        }
    }

    function initHardFilters() {
        ["f-min-score", "f-min-rtp", "f-max-vacancy"].forEach(function(id) {
            var input = document.getElementById(id);
            if (input) input.addEventListener("input", debouncedRescore);
        });
    }

    function initCompleteness() {
        var select = document.getElementById("min-completeness");
        if (select) select.addEventListener("change", function() { triggerRescore(1); });
        var marketSize = document.getElementById("market-size");
        if (marketSize) marketSize.addEventListener("change", function() { triggerRescore(1); });
    }

    function initZipSearch() {
        var input = document.getElementById("zip-search");
        if (input) {
            input.addEventListener("keyup", function (e) {
                if (e.key === "Enter" && input.value.trim().length === 5) {
                    htmx.ajax("GET", "/api/zip/" + input.value.trim(), {
                        target: "#detail-panel",
                        swap: "innerHTML",
                    });
                    document.getElementById("detail-panel").classList.add("active");
                    document.getElementById("results-container").style.display = "none";
                }
            });
        }
    }

    function initOptionalToggle() {
        var toggle = document.getElementById("optional-toggle");
        var vars = document.getElementById("optional-vars");
        if (toggle && vars) {
            toggle.addEventListener("click", function () {
                var isHidden = vars.style.display === "none";
                vars.style.display = isHidden ? "block" : "none";
                toggle.querySelector(".var-name").innerHTML = (isHidden ? "&#9660;" : "&#9654;") + " Optional Variables";
            });
        }
    }

    function initReset() {
        var btn = document.getElementById("btn-reset");
        if (btn) {
            btn.addEventListener("click", function () {
                document.querySelectorAll(".weight-slider").forEach(function (slider) {
                    slider.value = slider.defaultValue;
                    var badge = document.getElementById("badge-" + slider.dataset.key);
                    if (badge) badge.textContent = "W: " + slider.defaultValue;
                });
                var budgetMin = document.getElementById("budget-min");
                var budgetMax = document.getElementById("budget-max");
                if (budgetMin) budgetMin.value = "";
                if (budgetMax) budgetMax.value = "";
                var minComp = document.getElementById("min-completeness");
                if (minComp) minComp.value = "4";
                // Reset range sliders
                document.querySelectorAll(".range-slider").forEach(function (slider) {
                    slider.value = slider.dataset.default;
                });
                // Re-render range bars
                document.querySelectorAll(".range-slider.range-min").forEach(function (slider) {
                    var key = slider.dataset.key;
                    var bar = document.getElementById("range-bar-" + key);
                    var display = document.getElementById("range-display-" + key);
                    if (bar) { bar.style.left = "0%"; bar.style.width = "100%"; }
                    if (display) display.textContent = slider.dataset.default + "–" + document.querySelector('.range-slider.range-max[data-key="' + key + '"]').dataset.default;
                });
                triggerRescore(1);
            });
        }
    }

    function initRangeSliders() {
        function updateRangeBar(key) {
            var minSlider = document.querySelector('.range-slider.range-min[data-key="' + key + '"]');
            var maxSlider = document.querySelector('.range-slider.range-max[data-key="' + key + '"]');
            var bar = document.getElementById("range-bar-" + key);
            var display = document.getElementById("range-display-" + key);
            if (!minSlider || !maxSlider || !bar) return;

            var min = parseFloat(minSlider.min);
            var max = parseFloat(minSlider.max);
            var range = max - min;
            var low = parseFloat(minSlider.value);
            var high = parseFloat(maxSlider.value);

            // Enforce min <= max
            if (low > high) {
                if (minSlider === document.activeElement) minSlider.value = high;
                else maxSlider.value = low;
                low = parseFloat(minSlider.value);
                high = parseFloat(maxSlider.value);
            }

            var leftPct = ((low - min) / range) * 100;
            var widthPct = ((high - low) / range) * 100;
            bar.style.left = leftPct + "%";
            bar.style.width = widthPct + "%";

            if (display) display.textContent = low.toFixed(1) + "–" + high.toFixed(1);
        }

        document.querySelectorAll(".range-slider").forEach(function (slider) {
            var key = slider.dataset.key;
            updateRangeBar(key); // Initial render
            slider.addEventListener("input", function () {
                updateRangeBar(key);
                debouncedRescore();
            });
        });
    }

    function initSortableHeaders() {
        document.addEventListener("click", function (e) {
            var th = e.target.closest(".results-table thead th");
            if (!th) return;
            var table = th.closest("table");
            var tbody = table.querySelector("tbody");
            var rows = Array.from(tbody.querySelectorAll("tr"));
            var colIndex = Array.from(th.parentNode.children).indexOf(th);
            var isNumeric = th.classList.contains("num");
            var ascending = th.dataset.sortDir !== "asc";
            th.parentNode.querySelectorAll("th").forEach(function (h) { delete h.dataset.sortDir; });
            th.dataset.sortDir = ascending ? "asc" : "desc";
            rows.sort(function (a, b) {
                var aText = a.children[colIndex].textContent.trim().replace(/[$,%\u2014]/g, "");
                var bText = b.children[colIndex].textContent.trim().replace(/[$,%\u2014]/g, "");
                if (aText === "" || aText === "\u2014") aText = ascending ? "Infinity" : "-Infinity";
                if (bText === "" || bText === "\u2014") bText = ascending ? "Infinity" : "-Infinity";
                if (isNumeric || !isNaN(parseFloat(aText))) {
                    return ascending ? parseFloat(aText) - parseFloat(bText) : parseFloat(bText) - parseFloat(aText);
                }
                return ascending ? aText.localeCompare(bText) : bText.localeCompare(aText);
            });
            rows.forEach(function (row) { tbody.appendChild(row); });
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        restoreFromURL(); // Apply URL params to sliders BEFORE attaching listeners
        initSliders();
        initBudget();
        initStateFilter();
        initHardFilters();
        initCompleteness();
        initZipSearch();
        initOptionalToggle();
        initReset();
        initRangeSliders();
        initSortableHeaders();
        // If URL had custom params, rescore with them
        if (window.location.search) triggerRescore(1);
    });
})();
