let time = 1200; // 2 minutes

const timerEl = document.getElementById("timer");
const form = document.getElementById("examForm");

const countdown = setInterval(() => {
    let minutes = Math.floor(time / 60);
    let seconds = time % 60;

    timerEl.innerText =
        `${minutes}:${seconds < 10 ? '0' + seconds : seconds}`;

    time--;

    if (time < 0) {
        clearInterval(countdown);
        form.submit();
    }
}, 1000);
