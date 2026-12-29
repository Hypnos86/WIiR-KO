document.addEventListener("DOMContentLoaded", () => {
  const dialog = document.getElementById("login");
  if (!dialog) return;
  const password = dialog.querySelector("#password");
  const toggle = dialog.querySelector("#show-password");

  function setVisible(visible) {
    password.type = visible ? "text" : "password";
    toggle.setAttribute("aria-pressed", String(visible));
    toggle.querySelector("i").className = visible ? "bi bi-eye-slash" : "bi bi-eye";
  }

  toggle.addEventListener("click", () => setVisible(password.type === "password"));
  dialog.addEventListener("shown.bs.modal", () => dialog.querySelector("#username").focus());
  dialog.addEventListener("hidden.bs.modal", () => {
    password.value = "";
    setVisible(false);
    dialog.querySelector("#login-error")?.remove();
  });
  if (dialog.querySelector("#login-error")) new bootstrap.Modal(dialog).show();
});

function openHelpModal(button) {
  const url = $(button).data("url");
  $("#helpModal .modal-content").load(url);
  $("#helpModal").modal("show");
}

$(function () {
  $('[data-toggle="info"]').tooltip();
});

function snackbarFunction() {
  const tost = document.getElementById("snackbar");
  tost.className = "show";
  setTimeout(function () {
    tost.className = tost.className.replace("show", "");
  }, 4000);
}

function showLogInSnackbar() {
  try {
    const snackbar = document.getElementById("logIn");
    snackbar.className = "log-in show";
    setTimeout(function () {
      snackbar.className = snackbar.className.replace("log-in show", "log-in");
    }, 2000);
  } catch (error) {
    console.error(error);
  }
}
function showLogOutSnackbar() {
  try {
    const snackbar = document.getElementById("logOut");
    snackbar.className = "log-out show";
    setTimeout(function () {
      snackbar.className = snackbar.className.replace(
        "log-out show",
        "log-out"
      );
    }, 2000);
  } catch (error) {
    console.error(error);
  }
}
