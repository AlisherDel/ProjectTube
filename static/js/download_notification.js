document.addEventListener('DOMContentLoaded', function () {
    const downloadButtons = document.querySelectorAll('a.btn-primary');

    downloadButtons.forEach(function (button) {
        button.addEventListener('click', function (event) {
            event.preventDefault();

            // Предполагаемая скорость загрузки в байтах в секунду (например, 1 МБ/с)
            const downloadSpeed = 1 * 512 * 512;

            // Извлекаем размер файла из кнопки
            const fileSize = parseInt(button.getAttribute('data-filesize'));

            if (fileSize) {
                const downloadTime = Math.ceil(fileSize / downloadSpeed);
                const downloadTimeHours = Math.floor(downloadTime / 3600);
                const downloadTimeMinutes = Math.floor((downloadTime % 3600) / 60);
                const downloadTimeSeconds = downloadTime % 60;

                let timeString = '';
                if (downloadTimeHours > 0) {
                    timeString += `${downloadTimeHours} час `;
                }
                if (downloadTimeMinutes > 0) {
                    timeString += `${downloadTimeMinutes} мин `;
                }
                if (downloadTimeSeconds > 0) {
                    timeString += `${downloadTimeSeconds} сек`;
                }

                // Удаляем старое уведомление, если оно существует
                const oldAlert = document.querySelector('.alert-primary');
                if (oldAlert) {
                    oldAlert.remove();
                }

                const alertDiv = document.createElement('div');
                alertDiv.className = 'alert alert-primary';
                alertDiv.setAttribute('role', 'alert');
                alertDiv.innerHTML = `Скачивание началось, примерное время скачивания: ${timeString}`;

                const container = document.querySelector('.container.my-5');
                const headings = container.querySelectorAll('h1, h2, h3, h4, h5, h6');
                
                if (headings.length > 1) {
                    headings[1].parentNode.insertBefore(alertDiv, headings[1].nextSibling);
                } else if (headings.length > 0) {
                    headings[0].parentNode.insertBefore(alertDiv, headings[0].nextSibling);
                } else {
                    container.insertBefore(alertDiv, container.firstChild);
                }

                // Перенаправление пользователя к ссылке для скачивания
                window.location.href = button.href;
            }
        });
    });
});
