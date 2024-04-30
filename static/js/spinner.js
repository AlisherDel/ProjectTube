document.addEventListener("DOMContentLoaded", function() {
    var form = document.querySelector("form");
    form.addEventListener("submit", function() {
        document.getElementById("spinner").style.display = "block"; // Показать спиннер
    });
});
