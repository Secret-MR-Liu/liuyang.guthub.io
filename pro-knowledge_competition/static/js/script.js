const socket = io();

// 连接建立时获取初始数据
socket.on('connect', () => {
    console.log('Connected to server');
});

// 更新题目显示
socket.on('question_change', (question) => {
    const container = document.getElementById('question-container');
    const content = document.getElementById('question-content');
    const optionsContainer = document.getElementById('options-container');
    
    content.textContent = question.content;
    optionsContainer.innerHTML = '';
    
    if (question.options) {
        const options = JSON.parse(question.options);
        for (const [key, value] of Object.entries(options)) {
            const optionElement = document.createElement('div');
            optionElement.className = 'option';
            optionElement.textContent = `${key}. ${value}`;
            optionsContainer.appendChild(optionElement);
        }
    }
});

// 更新分数榜
socket.on('score_update', (data) => {
    const playerItem = document.querySelector(`#player-list li[data-id="${data.id}"]`);
    if (playerItem) {
        playerItem.querySelector('.score').textContent = data.score;
        
        // 添加分数变动动画
        const change = document.createElement('span');
        change.className = 'score-change';
        change.textContent = `+${data.change}`;
        change.style.color = 'green';
        playerItem.appendChild(change);
        
        setTimeout(() => {
            playerItem.removeChild(change);
        }, 2000);
    }
});

// 初始化选手列表
socket.on('player_list', (players) => {
    const playerList = document.getElementById('player-list');
    playerList.innerHTML = '';
    
    players.forEach(player => {
        const li = document.createElement('li');
        li.dataset.id = player.id;
        li.innerHTML = `
            <span class="name">${player.name}</span>
            <span class="score">${player.score}</span>
        `;
        playerList.appendChild(li);
    });
});