document.addEventListener("DOMContentLoaded", function () {
    const videoTab = document.getElementById('video-tab');
    const audioTab = document.getElementById('audio-tab');
    const videoContent = document.getElementById('video-content');
    const audioContent = document.getElementById('audio-content');

    videoTab.addEventListener('click', function (e) {
        e.preventDefault(); // Предотвратить переход по ссылке
        videoTab.classList.add('active');
        audioTab.classList.remove('active');
        videoContent.style.display = 'block';
        audioContent.style.display = 'none';
    });

    audioTab.addEventListener('click', function (e) {
        e.preventDefault(); // Предотвратить переход по ссылке
        audioTab.classList.add('active');
        videoTab.classList.remove('active');
        audioContent.style.display = 'block';
        videoContent.style.display = 'none';
    });
});