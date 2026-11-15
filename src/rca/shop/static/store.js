// The storefront's few behaviours: report clicks, add to cart, poll the funnel. Same-origin only; text is set with textContent.
(function () {
  const post = (body) =>
    fetch('/shop/event', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, credentials: 'same-origin', keepalive: true,
      body: JSON.stringify(body),
    });
  const num = (value) => (value === '' || value === undefined ? null : Number(value));

  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[data-event="click"]');
    if (link) {
      post({type: 'click', product_id: num(link.dataset.productId), query_id: num(link.dataset.queryId), position: num(link.dataset.position)});
    }
  });

  const button = document.getElementById('add-to-cart');
  if (button) {
    button.addEventListener('click', async () => {
      const status = document.getElementById('cart-status');
      const response = await post({
        type: 'add_to_cart', product_id: num(button.dataset.productId), query_id: num(button.dataset.queryId), position: num(button.dataset.position),
      });
      const body = await response.json();
      if (response.ok) {
        const cart = body.cart;
        status.textContent = `Added to cart. ${cart.items} item(s), $${cart.value.toFixed(2)}. Delivery fee $${cart.delivery_fee.toFixed(2)}.`;
      } else {
        status.textContent = body.error || 'Could not add to cart.';
      }
    });
  }

  const funnel = document.querySelector('[data-funnel]');
  if (funnel) {
    const show = (name, text) => { funnel.querySelector(`[data-field="${name}"]`).textContent = text; };
    const refresh = async () => {
      const response = await fetch('/shop/funnel/live', {credentials: 'same-origin'});
      if (!response.ok) { return; }
      const body = await response.json();
      const live = body.latest;
      ['sessions', 'searches', 'clicks', 'carts'].forEach((name) => show(name, String(live[name])));
      show('kpi', live.kpi === null ? 'n/a' : `${(live.kpi * 100).toFixed(1)}%`);
      show('note', live.provisional ? `The latest ${body.bucket_minutes} minutes are provisional.` : 'Complete.');
    };
    refresh();
    setInterval(refresh, 5000);
  }
})();
