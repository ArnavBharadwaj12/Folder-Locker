/**
 * Reusable WAI-ARIA dropdown (combobox/listbox) component.
 *
 * Usage:
 *   createDropdown({
 *     triggerElement: HTMLElement, // The button that opens the dropdown
 *     containerElement: HTMLElement, // The modal overlay (for popup layer)
 *     options: [{ value, label, disabled? }],
 *     value: string, // Current selected value
 *     onChange: (value) => void, // Callback when selection changes
 *   })
 *
 * Returns { destroy() } to clean up event listeners.
 */

function createDropdown({ triggerElement, containerElement, options, value, onChange }) {
  // Create or get popup layer (sibling of dialog card, after it)
  let popupLayer = containerElement.querySelector(".fl-popup-layer");
  if (!popupLayer) {
    popupLayer = document.createElement("div");
    popupLayer.className = "fl-popup-layer";
    // Insert after the modal card (which is the first child with fl-modal-card class)
    const modalCard = containerElement.querySelector(".fl-modal-card");
    if (modalCard && modalCard.nextSibling) {
      containerElement.insertBefore(popupLayer, modalCard.nextSibling);
    } else {
      containerElement.appendChild(popupLayer);
    }
  }

  const menu = document.createElement("div");
  menu.className = "fl-dropdown-menu";
  menu.role = "listbox";
  menu.style.display = "none";
  menu.style.position = "fixed"; // Use fixed since popup layer is fixed and covers viewport
  menu.style.zIndex = "10000"; // Above popup layer (z-9999)

  // Create option elements
  const optionElements = [];
  options.forEach((opt, index) => {
    const optEl = document.createElement("div");
    optEl.className = "fl-dropdown-option";
    optEl.role = "option";
    optEl.setAttribute("data-value", opt.value);
    optEl.setAttribute("aria-selected", value === opt.value ? "true" : "false");
    optEl.textContent = opt.label;
    if (opt.disabled) {
      optEl.classList.add("disabled");
      optEl.setAttribute("aria-disabled", "true");
    }
    menu.appendChild(optEl);
    optionElements.push(optEl);
  });

  // Append menu to popup layer (not directly to containerElement)
  popupLayer.appendChild(menu);

  let isOpen = false;
  let focusedIndex = -1;
  let isPointerDown = false;

  // Update selection state
  function updateSelection(selectedValue) {
    optionElements.forEach((opt) => {
      const isSelected = opt.getAttribute("data-value") === selectedValue;
      opt.classList.toggle("selected", isSelected);
      opt.setAttribute("aria-selected", isSelected ? "true" : "false");
    });
  }

  // Position menu based on trigger button relative to viewport (fixed positioning)
  function positionMenu() {
    const triggerRect = triggerElement.getBoundingClientRect();
    const menuRect = menu.getBoundingClientRect();
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;

    // Width: match trigger button exactly, but allow growth if label is wider
    let menuWidth = triggerRect.width;
    // Measure option text to ensure menu is wide enough for content
    const maxTextWidth = Math.max(...optionElements.map((opt) => opt.scrollWidth));
    if (maxTextWidth > menuWidth + 24) { // 24px for padding (12px * 2)
      menuWidth = maxTextWidth + 24;
    }
    // Clamp to viewport (16px padding on each side)
    menuWidth = Math.min(menuWidth, viewportWidth - 32);

    // Horizontal position: align left edge with trigger
    let left = triggerRect.left;
    // Clamp to viewport (16px padding on each side)
    if (left + menuWidth > viewportWidth - 16) {
      left = viewportWidth - menuWidth - 16;
    }
    if (left < 16) left = 16;

    // Vertical position: below trigger by default, flip up if no room
    // Gap of 4px matches CSS variable --fl-dropdown-gap
    const spaceBelow = viewportHeight - triggerRect.bottom - 16;
    const spaceAbove = triggerRect.top - 16;
    const openUp = spaceBelow < menuRect.height && spaceAbove > menuRect.height;

    let top;
    if (openUp) {
      top = triggerRect.top - menuRect.height - 4;
    } else {
      top = triggerRect.bottom + 4;
    }

    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
    menu.style.width = `${menuWidth}px`;

    // Add scroll class for long lists (>8 options)
    if (options.length > 8) {
      menu.classList.add("fl-dropdown-scroll");
    } else {
      menu.classList.remove("fl-dropdown-scroll");
    }
  }

  function open() {
    if (isOpen) return;
    isOpen = true;
    menu.style.display = "block";
    positionMenu();
    // Use requestAnimationFrame to ensure the DOM is updated before adding the open class
    requestAnimationFrame(() => {
      menu.classList.add("is-open");
      // Fallback: directly set styles in case transition never runs
      setTimeout(() => {
        if (isOpen) {
          menu.style.opacity = "1";
          menu.style.transform = "translateY(0) scale(1)";
        }
      }, 150);
    });
    triggerElement.setAttribute("aria-expanded", "true");
    triggerElement.classList.add("fl-dropdown-open");

    // Focus first selected option or first enabled option
    focusedIndex = optionElements.findIndex((opt) => opt.getAttribute("data-value") === value);
    if (focusedIndex === -1) {
      focusedIndex = optionElements.findIndex((opt) => !opt.classList.contains("disabled"));
    }
    if (focusedIndex === -1) focusedIndex = 0;

    optionElements.forEach((opt, i) => {
      opt.setAttribute("tabindex", i === focusedIndex ? "0" : "-1");
    });
    if (optionElements[focusedIndex]) {
      optionElements[focusedIndex].focus({ preventScroll: true });
    }
  }

  function close() {
    if (!isOpen) return;
    isOpen = false;
    menu.classList.remove("is-open");
    // Wait for transition to complete before hiding, or fallback after timeout
    const transitionDuration = 120; // Match CSS transition
    setTimeout(() => {
      if (!isOpen) {
        menu.style.display = "none";
      }
    }, transitionDuration);
    triggerElement.setAttribute("aria-expanded", "false");
    triggerElement.classList.remove("fl-dropdown-open");
    focusedIndex = -1;
    optionElements.forEach((opt) => {
      opt.setAttribute("tabindex", "-1");
    });
    triggerElement.focus({ preventScroll: true });
  }

  function select(value) {
    const selectedOpt = optionElements.find((opt) => opt.getAttribute("data-value") === value);
    if (selectedOpt && !selectedOpt.classList.contains("disabled")) {
      updateSelection(value);
      if (onChange) onChange(value);
      close();
    }
  }

  function focusOption(index) {
    if (index < 0) index = 0;
    if (index >= optionElements.length) index = optionElements.length - 1;
    focusedIndex = index;
    optionElements.forEach((opt, i) => {
      opt.setAttribute("tabindex", i === focusedIndex ? "0" : "-1");
    });
    optionElements[focusedIndex].focus({ preventScroll: true });
  }

  // Event handlers
  function onPointerDown(e) {
    isPointerDown = true;
  }

  function onClick(e) {
    if (isPointerDown) {
      isPointerDown = false;
      if (isOpen) {
        close();
      } else {
        open();
      }
    }
  }

  function onKeyDown(e) {
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown") {
      e.preventDefault();
      e.stopPropagation();
      open();
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  }

  function onOptionClick(e) {
    e.stopPropagation();
    const opt = e.currentTarget;
    const val = opt.getAttribute("data-value");
    select(val);
  }

  function onOptionKeyDown(e) {
    const opt = e.currentTarget;
    const index = optionElements.indexOf(opt);

    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      e.stopPropagation();
      const val = opt.getAttribute("data-value");
      select(val);
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      e.stopPropagation();
      focusOption(index + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      e.stopPropagation();
      focusOption(index - 1);
    } else if (e.key === "Home") {
      e.preventDefault();
      e.stopPropagation();
      focusOption(0);
    } else if (e.key === "End") {
      e.preventDefault();
      e.stopPropagation();
      focusOption(optionElements.length - 1);
    } else if (e.key === "Tab") {
      e.preventDefault();
      e.stopPropagation();
      close();
      // Move focus to next element
      const allFocusable = Array.from(containerElement.querySelectorAll("button, input, [tabindex]:not([tabindex='-1'])")).filter((el) => !el.disabled);
      const currentIndex = allFocusable.indexOf(opt);
      if (currentIndex >= 0 && currentIndex < allFocusable.length - 1) {
        allFocusable[currentIndex + 1].focus({ preventScroll: true });
      }
    } else if (e.key.length === 1) {
      // First letter jump
      const char = e.key.toLowerCase();
      const startIndex = (index + 1) % optionElements.length;
      const matchingIndex = optionElements.findIndex((opt, i) => {
        const ii = (startIndex + i) % optionElements.length;
        return optionElements[ii].textContent.trim().toLowerCase().startsWith(char);
      });
      if (matchingIndex !== -1) {
        e.preventDefault();
        e.stopPropagation();
        focusOption(matchingIndex);
      }
    }
  }

  function onOutsidePointerDown(e) {
    // Close if pointerdown is outside both menu and trigger
    if (!menu.contains(e.target) && !triggerElement.contains(e.target)) {
      close();
    }
  }

  function onWindowResize() {
    if (isOpen) {
      close(); // Close on resize to avoid positioning issues
    }
  }

  function onModalScroll() {
    if (isOpen) {
      close(); // Close on modal scroll to avoid positioning issues
    }
  }

  // Attach listeners
  triggerElement.addEventListener("pointerdown", onPointerDown);
  triggerElement.addEventListener("click", onClick);
  triggerElement.addEventListener("keydown", onKeyDown);

  optionElements.forEach((opt) => {
    opt.addEventListener("click", onOptionClick);
    opt.addEventListener("keydown", onOptionKeyDown);
  });

  document.addEventListener("pointerdown", onOutsidePointerDown);
  window.addEventListener("resize", onWindowResize);

  // Close on modal body scroll
  const modalBody = containerElement.querySelector(".fl-modal-body");
  if (modalBody) {
    modalBody.addEventListener("scroll", onModalScroll);
  }

  // Initial selection state
  updateSelection(value);

  // Cleanup function
  function destroy() {
    triggerElement.removeEventListener("pointerdown", onPointerDown);
    triggerElement.removeEventListener("click", onClick);
    triggerElement.removeEventListener("keydown", onKeyDown);
    optionElements.forEach((opt) => {
      opt.removeEventListener("click", onOptionClick);
      opt.removeEventListener("keydown", onOptionKeyDown);
    });
    document.removeEventListener("pointerdown", onOutsidePointerDown);
    window.removeEventListener("resize", onWindowResize);
    const modalBody = containerElement.querySelector(".fl-modal-body");
    if (modalBody) {
      modalBody.removeEventListener("scroll", onModalScroll);
    }
    menu.remove();
    // Only remove popup layer if it's empty (no other dropdowns using it)
    if (popupLayer.children.length === 0) {
      popupLayer.remove();
    }
  }

  return { destroy, open, close, select, updateSelection };
}

// Export for use in app.js
if (typeof module !== "undefined" && module.exports) {
  module.exports = { createDropdown };
}
