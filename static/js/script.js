document.addEventListener('DOMContentLoaded', function () {
    initMobileNav();
    initAddToCart();
    initShopQuantitySelectors();
    initCartControls();
    initCheckoutForm();
});

function initMobileNav() {
    const navToggle = document.querySelector('.nav-toggle');
    const navMenu = document.getElementById('primary-nav');
    if (!navToggle || !navMenu) return;

    function setMenuOpen(isOpen) {
        navMenu.classList.toggle('is-open', isOpen);
        navToggle.setAttribute('aria-expanded', String(isOpen));
        navToggle.setAttribute('aria-label', isOpen ? 'Close navigation menu' : 'Open navigation menu');
        const label = navToggle.querySelector('.nav-toggle-text');
        if (label) {
            label.textContent = isOpen ? 'Close' : 'Menu';
        }
    }

    navToggle.addEventListener('click', function () {
        const isOpen = !navMenu.classList.contains('is-open');
        setMenuOpen(isOpen);
    });

    navMenu.querySelectorAll('a').forEach(function (link) {
        link.addEventListener('click', function () {
            setMenuOpen(false);
        });
    });

    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && navMenu.classList.contains('is-open')) {
            setMenuOpen(false);
            navToggle.focus();
        }
    });

    document.addEventListener('click', function (event) {
        if (
            navMenu.classList.contains('is-open') &&
            !navMenu.contains(event.target) &&
            !navToggle.contains(event.target)
        ) {
            setMenuOpen(false);
        }
    });
}

function initAddToCart() {
    document.querySelectorAll('.add-to-cart').forEach(function (button) {
        button.addEventListener('click', function (event) {
            event.preventDefault();
            const productId = this.dataset.productId;
            let quantity = 1;

            const card = this.closest('.product-info');
            if (card) {
                const qtyInput = card.querySelector('.qty-input');
                if (qtyInput) {
                    const parsed = parseInt(qtyInput.value, 10);
                    quantity = Number.isFinite(parsed) && parsed >= 1 ? Math.min(99, parsed) : 1;
                    qtyInput.value = String(quantity);
                }
            }

            addToCart(productId, quantity, this);
        });
    });
}

function initShopQuantitySelectors() {
    document.querySelectorAll('.qty-minus').forEach(function (button) {
        button.addEventListener('click', function () {
            const input = document.getElementById('qty-' + this.dataset.productId);
            if (!input) return;
            const current = parseInt(input.value, 10) || 1;
            input.value = String(Math.max(1, current - 1));
        });
    });

    document.querySelectorAll('.qty-plus').forEach(function (button) {
        button.addEventListener('click', function () {
            const input = document.getElementById('qty-' + this.dataset.productId);
            if (!input) return;
            const current = parseInt(input.value, 10) || 1;
            input.value = String(Math.min(99, current + 1));
        });
    });
}

function initCartControls() {
    document.querySelectorAll('.cart-qty-minus').forEach(function (button) {
        button.addEventListener('click', function () {
            const productId = this.dataset.productId;
            const input = document.getElementById('cart-qty-' + productId);
            if (!input) return;
            const current = parseInt(input.value, 10) || 1;
            if (current > 1) {
                const next = current - 1;
                input.value = String(next);
                updateCart(productId, next, 'update');
            }
        });
    });

    document.querySelectorAll('.cart-qty-plus').forEach(function (button) {
        button.addEventListener('click', function () {
            const productId = this.dataset.productId;
            const input = document.getElementById('cart-qty-' + productId);
            if (!input) return;
            const current = parseInt(input.value, 10) || 1;
            if (current < 99) {
                const next = current + 1;
                input.value = String(next);
                updateCart(productId, next, 'update');
            }
        });
    });

    document.querySelectorAll('.cart-qty-input').forEach(function (input) {
        input.addEventListener('change', function () {
            const productId = this.id.replace('cart-qty-', '');
            let val = parseInt(this.value, 10);
            if (!Number.isFinite(val) || val < 1) val = 1;
            if (val > 99) val = 99;
            this.value = String(val);
            updateCart(productId, val, 'update');
        });
    });

    document.querySelectorAll('.btn-remove').forEach(function (button) {
        button.addEventListener('click', function () {
            const productId = this.dataset.productId;
            updateCart(productId, 0, 'remove');
        });
    });
}

function initCheckoutForm() {
    const form = document.getElementById('checkout-form');
    const summaryCard = document.querySelector('.checkout-summary-card');
    if (!form || !summaryCard) return;

    const subtotal = parseFloat(summaryCard.dataset.subtotal || '0');
    const promoDiscount = parseFloat(summaryCard.dataset.promo || '0');
    const deliveryFeeEl = document.getElementById('delivery-fee-display');
    const totalEl = document.getElementById('total-display');
    const addressInput = document.getElementById('address');
    const addressRequiredMark = document.getElementById('address-required-indicator');
    const addressOptionalLabel = document.getElementById('address-optional-indicator');
    const radios = form.querySelectorAll('input[name="delivery_method"]');

    function syncDeliveryUI(selectedValue) {
        const isDelivery = selectedValue === 'delivery';
        const deliveryFee = isDelivery ? 5.0 : 0.0;
        const total = Math.max(0, subtotal - promoDiscount + deliveryFee);

        if (deliveryFeeEl) {
            deliveryFeeEl.textContent = formatRM(deliveryFee);
        }
        if (totalEl) {
            totalEl.textContent = formatRM(total);
        }

        form.querySelectorAll('.radio-card').forEach(function (card) {
            const radio = card.querySelector('input[type="radio"]');
            card.classList.toggle('is-selected', Boolean(radio && radio.checked));
        });

        if (addressInput) {
            addressInput.required = isDelivery;
        }
        if (addressRequiredMark) {
            addressRequiredMark.hidden = !isDelivery;
        }
        if (addressOptionalLabel) {
            addressOptionalLabel.hidden = isDelivery;
        }
    }

    radios.forEach(function (radio) {
        radio.addEventListener('change', function () {
            syncDeliveryUI(this.value);
        });
    });

    const checkedRadio = form.querySelector('input[name="delivery_method"]:checked');
    if (checkedRadio) {
        syncDeliveryUI(checkedRadio.value);
    }

    form.addEventListener('submit', function () {
        const submitBtn = document.getElementById('place-order-btn');
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = 'Placing Order...';
        }
    });
}

function addToCart(productId, quantity, buttonEl) {
    const originalText = buttonEl ? buttonEl.textContent : '';
    if (buttonEl) {
        buttonEl.disabled = true;
        buttonEl.textContent = 'Adding...';
    }

    fetch('/add-to-cart', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            product_id: productId,
            quantity: quantity,
        }),
    })
        .then(function (response) {
            return response.json().then(function (data) {
                return { ok: response.ok, data: data };
            });
        })
        .then(function (result) {
            if (result.ok && result.data.success) {
                updateCartBadge(result.data.cart_count);
                showNotification(result.data.message || 'Added to cart.');
            } else {
                showNotification(
                    (result.data && result.data.message) || 'Could not add item to cart.',
                    'error'
                );
            }
        })
        .catch(function () {
            showNotification('Network error while adding to cart. Please try again.', 'error');
        })
        .finally(function () {
            if (buttonEl) {
                buttonEl.disabled = false;
                buttonEl.textContent = originalText;
            }
        });
}

function setCartRowBusy(productId, isBusy) {
    const row = document.querySelector('.cart-item[data-product-id="' + productId + '"]');
    if (!row) return;
    row.querySelectorAll('button, input').forEach(function (el) {
        el.disabled = isBusy;
    });
}

function showCartError(message) {
    const banner = document.getElementById('cart-error-banner');
    if (!banner) return;
    if (message) {
        banner.textContent = message;
        banner.hidden = false;
    } else {
        banner.textContent = '';
        banner.hidden = true;
    }
}

function updateCart(productId, quantity, action) {
    showCartError('');
    setCartRowBusy(productId, true);

    fetch('/update-cart', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            product_id: productId,
            quantity: quantity,
            action: action || 'update',
        }),
    })
        .then(function (response) {
            return response.json().then(function (data) {
                return { ok: response.ok, data: data };
            });
        })
        .then(function (result) {
            if (!result.ok || !result.data.success) {
                showCartError(
                    (result.data && result.data.message) || 'Unable to update cart. Please reload.'
                );
                return;
            }

            const data = result.data;
            updateCartBadge(data.cart_count);

            if (action === 'remove') {
                const removedRow = document.querySelector(
                    '.cart-item[data-product-id="' + productId + '"]'
                );
                if (removedRow) {
                    removedRow.remove();
                }
            }

            if (document.querySelector('.cart-summary')) {
                updateCartPage(data);
            }
        })
        .catch(function () {
            showCartError('Network error while updating your cart. Please try again.');
        })
        .finally(function () {
            setCartRowBusy(productId, false);
        });
}

function updateCartBadge(count) {
    const badge = document.getElementById('cart-badge');
    if (badge) {
        badge.textContent = String(count);
    }
}

function updateCartPage(data) {
    if (!data.items || data.items.length === 0) {
        window.location.reload();
        return;
    }

    // Update each line item's individual total and quantity value
    data.items.forEach(function (item) {
        const lineTotalEl = document.getElementById('cart-item-total-' + item.id);
        if (lineTotalEl) {
            lineTotalEl.textContent = formatRM(item.total);
        }
        const qtyInput = document.getElementById('cart-qty-' + item.id);
        if (qtyInput) {
            qtyInput.value = String(item.quantity);
        }
    });

    const subtotalEl = document.getElementById('cart-subtotal');
    const totalEl = document.getElementById('cart-total');
    const countEl = document.getElementById('cart-item-count');
    const promoRow = document.getElementById('cart-promo-row');
    const promoAmountEl = document.getElementById('cart-promo-amount');
    const promoSavings = document.getElementById('cart-promo-savings');
    const promoSavingsAmount = document.getElementById('cart-promo-savings-amount');
    const promoHint = document.getElementById('cart-promo-hint');

    if (subtotalEl) {
        subtotalEl.textContent = formatRM(data.subtotal);
    }
    if (promoRowEl && promoAmountEl) {
        if (promoDiscount > 0) {
            promoRowEl.style.display = 'flex';
            promoAmountEl.textContent = '- RM ' + promoDiscount.toFixed(2);
        } else {
            promoRowEl.style.display = 'none';
        }
    }
    if (promoSavingsEl) {
        if (promoDiscount > 0) {
            promoSavingsEl.style.display = 'block';
            promoSavingsEl.textContent = `🎉 You saved RM ${promoDiscount.toFixed(2)} with our promo!`;
        } else {
            promoSavingsEl.style.display = 'none';
        }
    }
    if (totalEl) {
        totalEl.textContent = formatRM(data.total);
    }
    if (countEl && countEl.parentElement) {
        const jarWord = data.cart_count === 1 ? 'jar' : 'jars';
        countEl.parentElement.innerHTML =
            'Subtotal (<span id="cart-item-count">' + data.cart_count + '</span> ' + jarWord + ')';
    }

    const hasPromo = Number(data.promo_discount) > 0;
    if (promoRow) {
        promoRow.hidden = !hasPromo;
    }
    if (promoAmountEl) {
        promoAmountEl.textContent = '- ' + formatRM(data.promo_discount);
    }
    if (promoSavings) {
        promoSavings.hidden = !hasPromo;
    }
    if (promoSavingsAmount) {
        promoSavingsAmount.textContent = formatRM(data.promo_discount);
    }
    if (promoHint) {
        promoHint.hidden = hasPromo;
    }
}

function formatRM(amount) {
    return 'RM ' + Number(amount || 0).toFixed(2);
}

function showNotification(message, type) {
    const notification = document.getElementById('notification');
    if (!notification) return;

    notification.textContent = message;
    notification.classList.toggle('is-error', type === 'error');
    notification.classList.add('show');

    window.clearTimeout(notification._hideTimer);
    notification._hideTimer = window.setTimeout(function () {
        notification.classList.remove('show');
    }, 3000);
}
