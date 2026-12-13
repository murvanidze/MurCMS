(function () {
  'use strict';

  var header = document.querySelector('.site-header');
  if (!header) return;
  var button = header.querySelector('.site-menu-toggle');
  var nav = header.querySelector('#site-nav');
  var languageToggle = header.querySelector('button.language-toggle');
  var languageList = header.querySelector('.language-menu-list');
  if (!nav || (!!languageToggle !== !!languageList)) return;

  var mobile = window.matchMedia('(max-width: 760px)');
  var openLabel = button?.dataset.labelOpen || button?.getAttribute('aria-label') || 'Open menu';
  var closeLabel = button?.dataset.labelClose || 'Close menu';
  var submenuToggles = nav.querySelectorAll('.submenu-toggle');
  var submenuItems = nav.querySelectorAll('.has-children');
  var nestedItems = nav.querySelectorAll('.site-menu ul .has-children');
  var wasMobile = mobile.matches;
  var focusBeforeResize = null;

  function focus(element) {
    if (element && element.getClientRects().length) element.focus({ preventScroll: true });
  }

  function setLanguageOpen(open, restore) {
    if (!languageToggle || !languageList) return;
    if (!open && restore && languageList.contains(document.activeElement)) focus(languageToggle);
    header.classList.toggle('is-language-open', open);
    languageToggle.setAttribute('aria-expanded', String(open));
  }

  function setSubmenu(item, open) {
    var toggle = item.querySelector(':scope > .site-menu-row > .submenu-toggle');
    if (!toggle) return;
    item.classList.toggle('is-submenu-open', open);
    toggle.setAttribute('aria-expanded', String(open));
    if (!open) {
      item.querySelectorAll('.is-submenu-open').forEach(function (child) {
        child.classList.remove('is-submenu-open');
        child.querySelector(':scope > .site-menu-row > .submenu-toggle')?.setAttribute('aria-expanded', 'false');
      });
    }
  }

  function setOpen(open, restore) {
    if (!open && restore && mobile.matches && nav.contains(document.activeElement)) focus(button);
    header.classList.toggle('is-menu-open', open);
    if (button) {
      button.setAttribute('aria-expanded', String(open));
      button.setAttribute('aria-label', open ? closeLabel : openLabel);
    }
    if (!open) submenuItems.forEach(function (item) { setSubmenu(item, false); });
  }

  button?.addEventListener('click', function () {
    setLanguageOpen(false, true);
    setOpen(!header.classList.contains('is-menu-open'), true);
  });

  if (languageToggle) {
    languageToggle.addEventListener('click', function () {
      setOpen(false, true);
      setLanguageOpen(!header.classList.contains('is-language-open'), true);
    });
  }

  submenuToggles.forEach(function (toggle) {
    toggle.addEventListener('click', function () {
      var item = toggle.closest('.has-children');
      if (item) setSubmenu(item, toggle.getAttribute('aria-expanded') !== 'true');
    });
  });

  function placeNestedSubmenu(item) {
    item.classList.remove('submenu-opens-left');
    if (mobile.matches) return;
    var submenu = item.querySelector(':scope > ul');
    if (submenu && submenu.getBoundingClientRect().right > document.documentElement.clientWidth) {
      item.classList.add('submenu-opens-left');
    }
  }

  nestedItems.forEach(function (item) {
    item.addEventListener('mouseenter', function () { placeNestedSubmenu(item); });
    item.addEventListener('focusin', function () { placeNestedSubmenu(item); });
  });

  // Desktop retains the existing hover/focus navigation. Escape dismisses a
  // dropdown even while its owning link is focused; a new entry reopens it.
  submenuItems.forEach(function (item) {
    item.addEventListener('mouseenter', function () {
      if (!mobile.matches) item.classList.remove('is-submenu-dismissed');
    });
    item.addEventListener('focusout', function (event) {
      if (!item.contains(event.relatedTarget) && !item.matches(':hover')) item.classList.remove('is-submenu-dismissed');
    });
    item.addEventListener('mouseleave', function () {
      if (!item.contains(document.activeElement)) item.classList.remove('is-submenu-dismissed');
    });
    item.addEventListener('focusin', function (event) {
      if (!item.contains(event.relatedTarget)) item.classList.remove('is-submenu-dismissed');
    });
  });

  function desktopDropdown(active) {
    var item = active.closest('.has-children');
    while (item && nav.contains(item)) {
      var list = item.querySelector(':scope > ul');
      // Mega-menu columns are static, so dismiss the owning outer dropdown.
      if (list && list.getClientRects().length && getComputedStyle(list).position === 'absolute') return item;
      item = item.parentElement.closest('.has-children');
    }
    return null;
  }

  document.addEventListener('keydown', function (event) {
    var active = document.activeElement;
    if (event.key === 'ArrowDown' && !mobile.matches && nav.contains(active)) {
      var owner = active.closest('.site-menu-row')?.parentElement;
      if (owner?.classList.contains('has-children') && owner.classList.contains('is-submenu-dismissed')) {
        owner.classList.remove('is-submenu-dismissed');
        focus(owner.querySelector(':scope > ul')?.querySelector('a'));
        event.preventDefault();
      }
      return;
    }
    if (event.key !== 'Escape' || event.defaultPrevented) return;
    if (header.classList.contains('is-language-open') && (active === languageToggle || languageList?.contains(active))) {
      setLanguageOpen(false, true);
    } else if (mobile.matches && header.classList.contains('is-menu-open') && (active === button || nav.contains(active))) {
      var item = active.closest('.is-submenu-open');
      if (item && nav.contains(item)) {
        focus(item.querySelector(':scope > .site-menu-row > .submenu-toggle'));
        setSubmenu(item, false);
      } else {
        setOpen(false, true);
      }
    } else if (!mobile.matches && nav.contains(active)) {
      var dropdown = desktopDropdown(active);
      if (!dropdown) return;
      focus(dropdown.querySelector(':scope > .site-menu-row > a'));
      dropdown.classList.add('is-submenu-dismissed');
    } else {
      return;
    }
    event.preventDefault();
  });

  function ordinaryLink(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return false;
    var link = event.target.closest('a');
    return link && (!link.target || link.target === '_self') && !link.hasAttribute('download');
  }

  nav.addEventListener('click', function (event) {
    if (ordinaryLink(event)) setOpen(false, true);
  });
  languageList?.addEventListener('click', function (event) {
    if (ordinaryLink(event)) setLanguageOpen(false, true);
  });

  document.addEventListener('focusin', function (event) {
    if (languageToggle && event.target !== languageToggle && !languageList.contains(event.target)) setLanguageOpen(false, false);
    if (mobile.matches && event.target !== button && !nav.contains(event.target)) setOpen(false, false);
  });
  document.addEventListener('focusout', function (event) {
    // A control hidden by the breakpoint can lose focus before the change listener runs.
    if (!event.relatedTarget && wasMobile !== mobile.matches && (event.target === button || nav.contains(event.target))) {
      focusBeforeResize = event.target;
    }
  });
  document.addEventListener('click', function (event) {
    if (!header.contains(event.target)) {
      setOpen(false, true);
      setLanguageOpen(false, true);
    }
  });

  mobile.addEventListener('change', function () {
    var active = focusBeforeResize || document.activeElement;
    wasMobile = mobile.matches;
    focusBeforeResize = null;
    submenuItems.forEach(function (item) { item.classList.remove('is-submenu-dismissed'); });
    if (mobile.matches && nav.contains(active)) {
      setOpen(true, false);
      var parent = active.closest('.has-children');
      while (parent && nav.contains(parent)) {
        setSubmenu(parent, true);
        parent = parent.parentElement.closest('.has-children');
      }
      if (active !== document.activeElement) focus(active);
    } else {
      if (!mobile.matches && (active === button || active?.matches('.submenu-toggle'))) {
        focus(active === button ? nav.querySelector('a') : active.parentElement.querySelector('a'));
      }
      setOpen(false, false);
    }
  });

  // Only hide links after every listener has been installed successfully.
  header.classList.add('is-menu-ready');
})();
