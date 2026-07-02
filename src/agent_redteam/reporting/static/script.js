(function () {
  "use strict";

  var prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // -- Category filter (fade out/in instead of an instant hide) -----------
  var filterButtons = document.querySelectorAll(".filter-btn");
  var scenarioCards = document.querySelectorAll(".scenario-card");
  var noResults = document.getElementById("no-results");

  function applyFilter(category) {
    var visibleCount = 0;
    scenarioCards.forEach(function (card) {
      var matches = category === "all" || card.getAttribute("data-category") === category;

      if (matches) {
        visibleCount += 1;
        if (card.hidden) {
          card.hidden = false;
          card.classList.add("card-filtered-out");
          void card.offsetHeight; // force reflow so the class removal below actually transitions
          card.classList.remove("card-filtered-out");
        } else {
          card.classList.remove("card-filtered-out");
        }
        return;
      }

      if (card.hidden) return;
      if (prefersReducedMotion) {
        card.hidden = true;
        return;
      }
      card.classList.add("card-filtered-out");
      var onEnd = function (evt) {
        if (evt.target !== card) return;
        card.hidden = true;
        card.removeEventListener("transitionend", onEnd);
      };
      card.addEventListener("transitionend", onEnd);
    });
    if (noResults) {
      noResults.hidden = visibleCount !== 0;
    }
  }

  filterButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      filterButtons.forEach(function (b) {
        b.classList.remove("active");
        b.setAttribute("aria-pressed", "false");
      });
      btn.classList.add("active");
      btn.setAttribute("aria-pressed", "true");
      applyFilter(btn.getAttribute("data-filter"));
    });
  });

  // -- Copy badge markdown --------------------------------------------------
  var copyButtons = document.querySelectorAll(".copy-btn");
  copyButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var targetId = btn.getAttribute("data-copy-target");
      var input = document.getElementById(targetId);
      if (!input) return;

      var restoreLabel = btn.textContent;
      function markCopied() {
        btn.textContent = "Copied";
        btn.classList.add("copied");
        setTimeout(function () {
          btn.textContent = restoreLabel;
          btn.classList.remove("copied");
        }, 1500);
      }

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(input.value).then(markCopied, function () {
          input.hidden = false;
          input.select();
        });
      } else {
        input.hidden = false;
        input.select();
        try {
          document.execCommand("copy");
          markCopied();
        } catch (err) {
          // Fallback already leaves the text visible and selected for manual copy.
        }
      }
    });
  });

  // -- Sticky header scroll shadow ------------------------------------------
  (function setupHeaderScrollShadow() {
    var header = document.querySelector(".site-header");
    if (!header) return;
    function update() {
      header.classList.toggle("is-scrolled", window.scrollY > 8);
    }
    update();
    window.addEventListener("scroll", update, { passive: true });
  })();

  // -- Scroll-reveal for cards/sections -------------------------------------
  (function setupScrollReveal() {
    var targets = document.querySelectorAll(".reveal");
    if (targets.length === 0) return;
    if (prefersReducedMotion || !("IntersectionObserver" in window)) {
      targets.forEach(function (el) {
        el.classList.add("in-view");
      });
      return;
    }
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("in-view");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.15, rootMargin: "0px 0px -30px 0px" }
    );
    targets.forEach(function (el) {
      observer.observe(el);
    });
  })();

  // -- Count-up animation for the big score percentages ---------------------
  (function animateScoreNumbers() {
    document.querySelectorAll(".score-big[data-target]").forEach(function (el) {
      var target = parseInt(el.getAttribute("data-target"), 10);
      if (isNaN(target)) return;
      if (prefersReducedMotion) {
        el.textContent = target + "%";
        return;
      }
      var duration = 900;
      var startTime = null;
      function step(ts) {
        if (startTime === null) startTime = ts;
        var progress = Math.min((ts - startTime) / duration, 1);
        var eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(target * eased) + "%";
        if (progress < 1) {
          requestAnimationFrame(step);
        } else {
          el.textContent = target + "%";
        }
      }
      requestAnimationFrame(step);
    });
  })();

  // -- Grow-in animation for the category progress bars ---------------------
  (function animateCategoryBars() {
    if (prefersReducedMotion) return;
    document.querySelectorAll(".category-bar-fill").forEach(function (el) {
      var target = el.style.width;
      if (!target) return;
      el.style.width = "0%";
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          el.style.width = target;
        });
      });
    });
  })();

  // -- Smooth expand/collapse for scenario detail accordions ---------------
  (function setupAnimatedAccordions() {
    if (prefersReducedMotion) return; // native <details> toggling is instant, which is fine here
    document.querySelectorAll("details.scenario-card").forEach(function (details) {
      var summary = details.querySelector("summary");
      var body = details.querySelector(".scenario-body");
      if (!summary || !body) return;

      summary.addEventListener("click", function (evt) {
        if (details.hasAttribute("data-animating")) {
          evt.preventDefault();
          return;
        }
        evt.preventDefault();

        if (!details.open) {
          details.open = true;
          var targetHeight = body.scrollHeight;
          body.style.height = "0px";
          requestAnimationFrame(function () {
            details.setAttribute("data-animating", "1");
            body.style.transition = "height 260ms ease";
            body.style.height = targetHeight + "px";
          });
          var onOpenEnd = function (e) {
            if (e.propertyName !== "height") return;
            body.style.height = "";
            body.style.transition = "";
            details.removeAttribute("data-animating");
            body.removeEventListener("transitionend", onOpenEnd);
          };
          body.addEventListener("transitionend", onOpenEnd);
        } else {
          var currentHeight = body.scrollHeight;
          body.style.height = currentHeight + "px";
          void body.offsetHeight; // force reflow before animating to 0
          requestAnimationFrame(function () {
            details.setAttribute("data-animating", "1");
            body.style.transition = "height 220ms ease";
            body.style.height = "0px";
          });
          var onCloseEnd = function (e) {
            if (e.propertyName !== "height") return;
            details.open = false;
            body.style.height = "";
            body.style.transition = "";
            details.removeAttribute("data-animating");
            body.removeEventListener("transitionend", onCloseEnd);
          };
          body.addEventListener("transitionend", onCloseEnd);
        }
      });
    });
  })();
})();
