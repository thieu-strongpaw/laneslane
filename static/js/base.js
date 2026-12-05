const navbar = document.querySelector(".navbar");
const menuButton = navbar?.querySelector(".menu-toggle");
const navLinks = navbar?.querySelector(".nav-links");

if (menuButton && navLinks) {
    navbar.dataset.collapsible = "";

    function setMenuOpen(isOpen) {
        navLinks.classList.toggle("active", isOpen);
        menuButton.setAttribute("aria-expanded", String(isOpen));
    }

    menuButton.addEventListener("click", () => {
        setMenuOpen(menuButton.getAttribute("aria-expanded") === "false");
    });

    navbar.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && menuButton.offsetWidth && navLinks.classList.contains("active")) {
            setMenuOpen(false);
            menuButton.focus();
        }
    });
}
