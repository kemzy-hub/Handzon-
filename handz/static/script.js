// Mark as Read functionality for notifications
document.addEventListener('DOMContentLoaded', function () {
    const csrftoken = getCookie('csrftoken');

    document.querySelectorAll('.mark-as-read-btn').forEach(button => {
        button.addEventListener('click', function () {
            const notifId = this.dataset.notificationId;
            if (!notifId) return;

            // avoid double submits
            this.disabled = true;

            fetch(`/notifications/mark-read/${notifId}/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrftoken,
                    'Content-Type': 'application/json'
                }
            })
                .then(res => {
                    if (!res.ok) throw new Error('Failed to mark notification as read');
                    return res.json();
                })
                .then(data => {
                    if (!data.success) throw new Error(data.error || 'Unknown error');
                    markCardAsRead(this);
                    updateNotificationBadge(data.unread_total);
                })
                .catch(err => {
                    console.error('Error marking notification as read:', err);
                    this.disabled = false;
                });
        });
    });

    function markCardAsRead(button) {
        const notificationCard = button.closest('.notification-card');
        if (!notificationCard) return;

        notificationCard.classList.remove('unread');

        // Remove the "New" badge inside the card if present
        const newBadge = notificationCard.querySelector('.badge.bg-danger');
        if (newBadge) newBadge.remove();

        // Disable the button and show a read state
        button.classList.remove('btn-outline-success');
        button.classList.add('btn-outline-secondary');
        button.textContent = 'Read';
        button.disabled = true;
    }

    function updateNotificationBadge(unreadCount) {
        const badge = document.querySelector('.notification-btn .badge');
        const notifButton = document.querySelector('.notification-btn');

        if (unreadCount > 0) {
            if (badge) {
                badge.textContent = unreadCount;
            } else if (notifButton) {
                const newBadge = document.createElement('span');
                newBadge.className = 'badge rounded-pill';
                newBadge.textContent = unreadCount;
                notifButton.appendChild(newBadge);
            }
            if (notifButton) notifButton.classList.add('pulse');
        } else {
            if (badge) badge.remove();
            if (notifButton) notifButton.classList.remove('pulse');
        }
    }

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }
});

// Toast Notification Functionality
window.showToast = function (message, tags = 'info') {
    let toastContainer = document.getElementById('toast-container');
    if (!toastContainer) {
        toastContainer = document.createElement('div');
        toastContainer.id = 'toast-container';
        toastContainer.className = 'toast-container position-fixed top-0 end-0 p-3';
        toastContainer.style.zIndex = '1055'; // Ensure it's on top of modals
        document.body.appendChild(toastContainer);
    }

    // Map Django tags to Bootstrap colors
    let bgClass = 'text-bg-primary'; // default
    if (tags && tags.includes('success')) bgClass = 'text-bg-success';
    else if (tags && (tags.includes('error') || tags.includes('danger'))) bgClass = 'text-bg-danger';
    else if (tags && tags.includes('warning')) bgClass = 'text-bg-warning';
    else if (tags && tags.includes('info')) bgClass = 'text-bg-info';

    const toastHtml = `
        <div class="toast align-items-center ${bgClass} border-0" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="d-flex">
                <div class="toast-body">
                    ${message}
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        </div>
    `;

    const toastElement = document.createElement('div');
    toastElement.innerHTML = toastHtml;
    const toastNode = toastElement.firstElementChild;
    toastContainer.appendChild(toastNode);

    const toast = new bootstrap.Toast(toastNode);
    toast.show();

    // Remove from DOM after hidden
    toastNode.addEventListener('hidden.bs.toast', () => {
        toastNode.remove();
    });
};
