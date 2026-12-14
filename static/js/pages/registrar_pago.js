// Registrar un pago (abono) a una venta pendiente o lista, sin entregarla.
// Botón: .btn-registrar-pago[data-id][data-saldo] · Modal: modal_registrar_pago()
import { abrirModal, cerrarModal } from '../components/modal.js';
import { mostrarFeedback, redirigirConFeedback, csrfFetch, fmtDinero } from '../base/helpers.js';

let ventaAbono = null;
let saldoAbono = 0;

function montoValido() {
    const monto = parseFloat(document.getElementById("abonoMonto").value);
    return monto > 0 && monto <= saldoAbono + 0.001;
}

function actualizarBoton() {
    const metodo = document.getElementById("abonoMetodo").value;
    document.getElementById("btnConfirmarAbono").disabled = !(metodo && montoValido());
}

function abrirModalAbono(idVenta, saldo) {
    ventaAbono = idVenta;
    saldoAbono = saldo;
    document.getElementById("abonoSaldo").textContent = fmtDinero(saldo);
    const monto = document.getElementById("abonoMonto");
    monto.value = "";
    monto.max   = saldo.toFixed(2);
    document.getElementById("abonoMetodo").value = "";
    actualizarBoton();
    abrirModal("modalRegistrarPago");
    monto.focus();
}

function confirmarAbono() {
    const btn    = document.getElementById("btnConfirmarAbono");
    const monto  = document.getElementById("abonoMonto").value;
    const metodo = document.getElementById("abonoMetodo").value;
    if (btn.disabled || !ventaAbono) return;

    if (!montoValido()) {
        mostrarFeedback(`El monto debe ser mayor a 0 y no mayor a ${fmtDinero(saldoAbono)}.`, "error");
        return;
    }

    const textoOriginal = btn.textContent;
    btn.disabled    = true;
    btn.textContent = "Procesando...";

    csrfFetch("/ventas/abono", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_venta: ventaAbono, monto, metodo_pago: metodo }),
    })
        .then(r => r.json())
        .then(res => {
            if (res.ok) {
                cerrarModal("modalRegistrarPago");
                redirigirConFeedback(location.pathname + location.search, res.message, "success");
            } else {
                btn.disabled    = false;
                btn.textContent = textoOriginal;
                mostrarFeedback(res.error || "Error al registrar el pago", "error");
            }
        })
        .catch(() => {
            btn.disabled    = false;
            btn.textContent = textoOriginal;
            mostrarFeedback("Error de conexión al registrar el pago.", "error");
        });
}

document.addEventListener("click", e => {
    const btn = e.target.closest(".btn-registrar-pago");
    if (!btn) return;
    abrirModalAbono(parseInt(btn.dataset.id), parseFloat(btn.dataset.saldo));
});

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("abonoMonto")?.addEventListener("input", actualizarBoton);
    document.getElementById("abonoMetodo")?.addEventListener("change", actualizarBoton);
    document.getElementById("btnConfirmarAbono")?.addEventListener("click", confirmarAbono);
});
