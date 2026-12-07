(function () {
  "use strict";

  const root = document.body.dataset.root || "";
  const page = document.body.dataset.page || "";
  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ----------------------------------------------------------------------
     Theme
     ---------------------------------------------------------------------- */

  const themeButton = document.querySelector("[data-theme-toggle]");
  const themeMeta = document.querySelector('meta[name="theme-color"]');

  function currentTheme() {
    return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  }

  function syncThemeButton() {
    if (!themeButton) return;
    const isDark = currentTheme() === "dark";
    themeButton.setAttribute("aria-label", isDark ? "切换浅色模式" : "切换深色模式");
    themeButton.setAttribute("title", isDark ? "切换浅色模式" : "切换深色模式");
    if (themeMeta) themeMeta.setAttribute("content", isDark ? "#151513" : "#f6f4ee");
  }

  syncThemeButton();

  if (themeButton) {
    themeButton.addEventListener("click", function () {
      const next = currentTheme() === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem("theme", next);
      } catch (error) {
        /* Storage can be unavailable in private contexts. */
      }
      syncThemeButton();
    });
  }

  /* ----------------------------------------------------------------------
     Header + reading progress
     ---------------------------------------------------------------------- */

  const header = document.querySelector("[data-header]");
  const progress = document.querySelector("[data-reading-progress]");
  let ticking = false;

  function onScroll() {
    const y = window.scrollY || window.pageYOffset;
    if (header) header.classList.toggle("is-scrolled", y > 12);

    if (progress) {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const ratio = max > 0 ? Math.min(1, Math.max(0, y / max)) : 0;
      progress.style.transform = "scaleX(" + ratio.toFixed(4) + ")";
    }
    ticking = false;
  }

  function requestScroll() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(onScroll);
    }
  }

  window.addEventListener("scroll", requestScroll, { passive: true });
  window.addEventListener("resize", requestScroll, { passive: true });
  onScroll();

  /* ----------------------------------------------------------------------
     Reveal on scroll
     ---------------------------------------------------------------------- */

  const revealItems = Array.prototype.slice.call(document.querySelectorAll(".reveal"));

  if (prefersReducedMotion || !("IntersectionObserver" in window)) {
    revealItems.forEach(function (item) {
      item.classList.add("is-visible");
    });
  } else {
    const io = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: "0px 0px -6% 0px" }
    );

    revealItems.forEach(function (item) {
      io.observe(item);
    });
  }

  /* ----------------------------------------------------------------------
     Footer year
     ---------------------------------------------------------------------- */

  document.querySelectorAll("[data-year]").forEach(function (el) {
    el.textContent = String(new Date().getFullYear());
  });

  /* ----------------------------------------------------------------------
     Search
     ---------------------------------------------------------------------- */

  const dialog = document.querySelector("[data-search-dialog]");
  const openButton = document.querySelector("[data-search-open]");
  const closeButton = document.querySelector("[data-search-close]");
  const input = document.querySelector("[data-search-input]");
  const resultsBox = document.querySelector("[data-search-results]");
  const hint = document.querySelector("[data-search-hint]");

  if (!dialog || !input || !resultsBox) return;

  let index = null;
  let indexPromise = null;
  let activeIndex = -1;
  let lastResults = [];

  function normalize(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function escapeRegExp(value) {
    return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function highlight(text, terms) {
    let safe = escapeHtml(text);
    if (!terms.length) return safe;
    const sorted = terms.slice().sort(function (a, b) {
      return b.length - a.length;
    });
    const pattern = sorted.map(escapeRegExp).join("|");
    if (!pattern) return safe;
    try {
      return safe.replace(new RegExp("(" + pattern + ")", "gi"), "<mark>$1</mark>");
    } catch (error) {
      return safe;
    }
  }

  function loadIndex() {
    if (indexPromise) return indexPromise;
    indexPromise = fetch(root + "search-index.json", { credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) throw new Error("Could not load search index");
        return response.json();
      })
      .then(function (data) {
        index = data;
        return data;
      })
      .catch(function () {
        index = [];
        return index;
      });
    return indexPromise;
  }

  function scorePost(post, terms) {
    const title = normalize(post.title);
    const summary = normalize(post.summary);
    const content = normalize(post.content);
    const tags = normalize((post.tags || []).join(" "));
    let score = 0;

    terms.forEach(function (term) {
      if (!term) return;
      if (title.indexOf(term) !== -1) score += 12;
      if (tags.indexOf(term) !== -1) score += 6;
      if (summary.indexOf(term) !== -1) score += 4;
      if (content.indexOf(term) !== -1) score += 1;
    });

    return score;
  }

  function makeExcerpt(post, terms) {
    const content = String(post.content || "");
    if (!terms.length) return content.slice(0, 90);

    let position = -1;
    for (let i = 0; i < terms.length; i += 1) {
      const found = content.toLowerCase().indexOf(terms[i]);
      if (found !== -1 && (position === -1 || found < position)) position = found;
    }

    if (position === -1) return content.slice(0, 90);
    const start = Math.max(0, position - 26);
    const end = Math.min(content.length, position + 70);
    return (start > 0 ? "…" : "") + content.slice(start, end) + (end < content.length ? "…" : "");
  }

  function renderResults(query) {
    const terms = normalize(query).split(" ").filter(Boolean);
    resultsBox.innerHTML = "";
    activeIndex = -1;

    if (!terms.length) {
      hint.hidden = false;
      hint.textContent = "输入关键词开始搜索。";
      lastResults = [];
      return;
    }

    if (!index) {
      hint.hidden = false;
      hint.textContent = "正在索引文章…";
      lastResults = [];
      return;
    }

    const matches = index
      .map(function (post) {
        return { post: post, score: scorePost(post, terms) };
      })
      .filter(function (entry) {
        return entry.score > 0;
      })
      .sort(function (a, b) {
        return b.score - a.score;
      })
      .slice(0, 12);

    lastResults = matches;

    if (!matches.length) {
      hint.hidden = false;
      hint.textContent = "没有找到相关文章，换一个关键词试试。";
      return;
    }

    hint.hidden = true;
    matches.forEach(function (entry, i) {
      const post = entry.post;
      const link = document.createElement("a");
      link.className = "search-result";
      link.href = root + post.url;
      link.dataset.index = String(i);
      link.innerHTML =
        '<div class="search-result-meta"><span>' +
        escapeHtml(post.category) +
        "</span><span>" +
        escapeHtml(post.dateDisplay) +
        "</span></div>" +
        '<div class="search-result-title">' +
        highlight(post.title, terms) +
        "</div>" +
        '<div class="search-result-excerpt">' +
        highlight(makeExcerpt(post, terms), terms) +
        "</div>";
      resultsBox.appendChild(link);
    });
  }

  function setActive(nextIndex) {
    const items = Array.prototype.slice.call(resultsBox.querySelectorAll(".search-result"));
    if (!items.length) return;

    activeIndex = (nextIndex + items.length) % items.length;
    items.forEach(function (item, i) {
      item.classList.toggle("is-active", i === activeIndex);
    });
    items[activeIndex].scrollIntoView({ block: "nearest" });
  }

  function openSearch(query) {
    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }

    if (typeof query === "string") {
      input.value = query;
    }

    loadIndex().then(function () {
      renderResults(input.value);
    });

    window.setTimeout(function () {
      input.focus();
      input.select();
    }, 30);
  }

  function closeSearch() {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
    } else {
      dialog.removeAttribute("open");
    }
  }

  if (openButton) {
    openButton.addEventListener("click", function () {
      openSearch("");
    });
  }

  if (closeButton) {
    closeButton.addEventListener("click", closeSearch);
  }

  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) closeSearch();
  });

  input.addEventListener("input", function () {
    const value = input.value;
    loadIndex().then(function () {
      renderResults(value);
    });
  });

  input.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(activeIndex + 1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(activeIndex - 1);
    } else if (event.key === "Enter") {
      const current = resultsBox.querySelector(".search-result.is-active") ||
        resultsBox.querySelector(".search-result");
      if (current) {
        event.preventDefault();
        window.location.href = current.href;
      }
    }
  });

  document.addEventListener("keydown", function (event) {
    const isTyping =
      event.target instanceof HTMLElement &&
      (event.target.tagName === "INPUT" ||
        event.target.tagName === "TEXTAREA" ||
        event.target.isContentEditable);

    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openSearch("");
      return;
    }

    if (event.key === "/" && !isTyping && !dialog.open) {
      event.preventDefault();
      openSearch("");
      return;
    }

    if (event.key === "Escape" && dialog.open) {
      event.preventDefault();
      closeSearch();
    }
  });

  const initialQuery = new URLSearchParams(window.location.search).get("q");
  if (initialQuery) {
    if (document.readyState === "complete") {
      openSearch(initialQuery);
    } else {
      window.addEventListener("load", function () {
        openSearch(initialQuery);
      });
    }
  }
})();
