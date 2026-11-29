function greetPython() {
    const resultEl = document.getElementById('result');

    if (!window.pywebview || !window.pywebview.api) {
        resultEl.innerText = 'pywebview API is not available.';
        return;
    }

    window.pywebview.api.greet('World')
        .then(response => {
            resultEl.innerText = response;
        })
        .catch(error => {
            console.error(error);
            resultEl.innerText = 'Error calling Python.';
        });
}

document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('greetBtn');
    const whatsappButton = document.getElementById('whatsappBtn');
    const telegramButton = document.getElementById('telegramBtn');
    if (button) {
        button.addEventListener('click', greetPython);
    }
    if (whatsappButton) {
        whatsappButton.addEventListener('click', () => {
            const resultEl = document.getElementById('result');

            if (!window.pywebview || !window.pywebview.api) {
                resultEl.innerText = 'pywebview API is not available.';
                return;
            }

            window.pywebview.api.run_whatsapp()
                .then(response => {
                    resultEl.innerText = response;
                })
                .catch(error => {
                    console.error(error);
                    resultEl.innerText = 'Error calling Python.';
                });
        });
    }
    if (telegramButton) {
        telegramButton.addEventListener('click', () => {
            const resultEl = document.getElementById('result');

            if (!window.pywebview || !window.pywebview.api) {
                resultEl.innerText = 'pywebview API is not available.';
                return;
            }

            window.pywebview.api.run_telegram()
                .then(response => {
                    resultEl.innerText = response;
                })
                .catch(error => {
                    console.error(error);
                    resultEl.innerText = 'Error calling Python.';
                });
        });
    }
});
