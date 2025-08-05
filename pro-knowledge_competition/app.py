from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_socketio import SocketIO, emit
from database import db, Question, Player, AnswerRecord, init_db
import os
import pandas as pd
from datetime import datetime
import json
import re

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///quiz.db'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['ALLOWED_EXTENSIONS'] = {'xlsx', 'xls'}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
db.init_app(app)
socketio = SocketIO(app)

# 初始化数据库
with app.app_context():
    db.create_all()
    init_db()

# 辅助函数：检查文件扩展名
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# 辅助函数：解析选项字符串
def parse_options(options_str):
    if not options_str or pd.isna(options_str):
        return None
    
    try:
        # 尝试解析为JSON
        return json.loads(options_str)
    except json.JSONDecodeError:
        # 尝试解析为 A:选项1,B:选项2 格式
        options = {}
        pairs = re.split(r',\s*(?![^{}]*\})', options_str)
        for pair in pairs:
            if ':' in pair:
                key, value = pair.split(':', 1)
                options[key.strip()] = value.strip()
        return options if options else None

# app.py - 添加比赛管理
@app.route('/create_contest', methods=['POST'])
def create_contest():
    data = request.json
    contest = Contest(
        name=data['name'],
        start_time=datetime.strptime(data['start_time'], '%Y-%m-%d %H:%M'),
        end_time=datetime.strptime(data['end_time'], '%Y-%m-%d %H:%M')
    )
    db.session.add(contest)
    db.session.commit()
    return jsonify({'success': True})

# 导入题库路由
@app.route('/import_questions', methods=['POST'])
def import_questions():
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': '未选择文件'})
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': '未选择文件'})
    
    if not allowed_file(file.filename):
        return jsonify({'success': False, 'error': '不支持的文件类型'})
    
    try:
        # 保存上传文件
        filename = f"upload_{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        # 读取Excel文件
        df = pd.read_excel(file_path)
        required_columns = ['题型', '题干', '答案']
        if not all(col in df.columns for col in required_columns):
            return jsonify({'success': False, 'error': 'Excel缺少必要列：题型、题干、答案'})
        
        added_count = 0
        skipped_count = 0
        for index, row in df.iterrows():
            # 跳过空题干行
            if pd.isna(row['题干']) or not str(row['题干']).strip():
                skipped_count += 1
                continue
                
            # 解析选项
            options = parse_options(row.get('选项', ''))
            
            # 创建题目对象
            question = Question(
                type=row['题型'],
                content=str(row['题干']).strip(),
                options=json.dumps(options) if options else None,
                answer=str(row['答案']).strip(),
                points=int(row.get('分值', 10)))
            
            # 添加到数据库
            db.session.add(question)
            added_count += 1
        
        db.session.commit()
        
        # 广播题目更新
        questions = Question.query.all()
        socketio.emit('questions_updated', [q.to_dict() for q in questions])
        
        return jsonify({
            'success': True, 
            'added': added_count, 
            'skipped': skipped_count,
            'message': f'成功导入{added_count}道题目'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': f'导入失败: {str(e)}'})

# 手动添加题目路由
@app.route('/add_question', methods=['POST'])
def add_question():
    data = request.json
    required_fields = ['type', 'content', 'answer']
    
    if not all(field in data for field in required_fields):
        return jsonify({'success': False, 'error': '缺少必要字段'})
    
    try:
        # 创建题目对象
        question = Question(
            type=data['type'],
            content=data['content'],
            options=json.dumps(data.get('options')) if data.get('options') else None,
            answer=data['answer'],
            points=data.get('points', 10)
        )
        
        # 添加到数据库
        db.session.add(question)
        db.session.commit()
        
        # 广播题目更新
        questions = Question.query.all()
        socketio.emit('questions_updated', [q.to_dict() for q in questions])
        
        return jsonify({
            'success': True, 
            'id': question.id,
            'message': '题目添加成功'
        })
    
    except Exception as e:
        return jsonify({'success': False, 'error': f'添加失败: {str(e)}'})

# 获取所有题目
@app.route('/questions')
def get_questions():
    questions = Question.query.all()
    return jsonify([q.to_dict() for q in questions])

# 更新分数
@app.route('/update_score', methods=['POST'])
def update_score():
    data = request.json
    player = Player.query.get(data['id'])
    if player:
        player.score += data['change']
        db.session.commit()
        socketio.emit('score_update', {'id': player.id, 'score': player.score})
        return jsonify({'success': True})
    return jsonify({'error': '选手不存在'})

# 新增路由：获取未评分的简答题答案
@app.route('/unscored_answers')
def get_unscored_answers():
    # 使用正确的关联查询
    answers = AnswerRecord.query.filter_by(scored=False).join(Question).filter(Question.type == 'short').all()
    return jsonify([{
        'id': a.id,
        'player_id': a.player_id,
        'player_name': a.player.name,
        'answer': a.answer,
        'question_id': a.question_id,
        'question_content': a.question.content
    } for a in answers])

# 新增路由：评分简答题
@app.route('/score_answer', methods=['POST'])
def score_answer():
    data = request.json
    record = AnswerRecord.query.get(data['id'])
    if record:
        # 添加分值验证
        max_points = record.question.points
        points = min(data['points'], max_points)
        
        # 更新分数
        player = Player.query.get(record.player_id)
        player.score += points
        
        # 标记为已评分
        record.scored = True
        record.is_correct = points > 0
        
        db.session.commit()
        
        # 广播分数更新
        socketio.emit('score_update', {
            'id': player.id, 
            'score': player.score,
            'change': points
        })
        return jsonify({'success': True})
    return jsonify({'error': '记录不存在'})

# 添加智能评分建议
def generate_scoring_suggestions(answer, reference):
    """使用NLP技术生成评分建议"""
    # 简化的相似度计算
    similarity = SequenceMatcher(None, answer.lower(), reference.lower()).ratio()
    return {
        'similarity': similarity,
        'suggested_score': int(similarity * 10)  # 假设满分10分
    }
# 修正Excel解析逻辑
def parse_options(options_str):
    if not options_str or pd.isna(options_str):
        return None
    
    # 尝试直接解析为JSON
    try:
        return json.loads(options_str)
    except:
        # 处理A:选项1,B:选项2格式
        options = {}
        pairs = re.split(r',\s*(?=[A-Z]:)', options_str)
        for pair in pairs:
            if ':' in pair:
                key, value = pair.split(':', 1)
                options[key.strip()] = value.strip()
        return options

# 添加选手
@app.route('/add_player', methods=['POST'])
def add_player():
    data = request.json
    player = Player(name=data['name'])
    db.session.add(player)
    db.session.commit()
    socketio.emit('new_player', player.to_dict())
    return jsonify({'success': True})

# 切换题目
@socketio.on('change_question')
def handle_question_change(question_id):
    # 重置所有题目激活状态
    Question.query.update({'is_active': False})
    
    # 激活新题目
    question = Question.query.get(question_id)
    if question:
        question.is_active = True
        db.session.commit()
        socketio.emit('question_change', question.to_dict(), broadcast=True)
        socketio.emit('questions_updated', [q.to_dict() for q in Question.query.all()])

# 隐藏题目
@socketio.on('hide_question')
def handle_hide_question():
    Question.query.update({'is_active': False})
    db.session.commit()
    socketio.emit('hide_question', broadcast=True)
    socketio.emit('questions_updated', [q.to_dict() for q in Question.query.all()])

# 重置比赛
@socketio.on('reset_match')
def handle_reset_match():
    # 重置选手分数
    players = Player.query.all()
    for player in players:
        player.score = 0
        db.session.add(player)
    
    # 重置所有题目状态
    Question.query.update({'is_active': False})
    
    db.session.commit()
    
    # 广播更新
    socketio.emit('reset_match', broadcast=True)
    socketio.emit('player_list', [p.to_dict() for p in players])
    socketio.emit('questions_updated', [q.to_dict() for q in Question.query.all()])

# WebSocket连接
@socketio.on('connect')
def handle_connect():
    # 发送当前选手列表
    players = Player.query.all()
    emit('player_list', [p.to_dict() for p in players])
    
    # 发送当前激活的题目
    current_question = Question.query.filter_by(is_active=True).first()
    if current_question:
        emit('question_change', current_question.to_dict())
    
    # 发送所有题目
    questions = Question.query.all()
    emit('questions_updated', [q.to_dict() for q in questions])

# 提交答案
@socketio.on('submit_answer')
def handle_answer_submit(data):
    player = Player.query.get(data['player_id'])
    question = Question.query.get(data['question_id'])
    
    if not player or not question:
        return
    
    # 创建答题记录
    record = AnswerRecord(
        player_id=player.id,
        question_id=question.id,
        answer=data['answer']
    )
    
    # 自动评分逻辑（选择题和判断题）
    if question.type in ['single', 'multi', 'truefalse']:
        # 处理多选题答案
        if question.type == 'multi':
            correct_answer = ''.join(sorted(question.answer.strip().upper().replace(' ', '').split(',')))
            user_answer = ''.join(sorted(data['answer'].strip().upper().replace(' ', '').split(',')))
        # 处理判断题
        elif question.type == 'truefalse':
            user_answer = "T" if data['answer'] == "true" else "F"
            correct_answer = question.answer.strip().upper()
        else:
            correct_answer = question.answer.strip().upper()
            user_answer = data['answer'].strip().upper()
        
        # 验证答案
        is_correct = correct_answer == user_answer
        
        # 更新分数
        if is_correct:
            player.score += question.points
            record.is_correct = True
            record.scored = True
            
            # 广播分数更新
            socketio.emit('score_update', {
                'id': player.id, 
                'score': player.score,
                'change': question.points
            })
    
    db.session.add(record)
    db.session.commit()
   
    # 简答题通知管理员评分
    if question.type == 'short':
        socketio.emit('new_short_answer', {
            'player_id': player.id,
            'player_name': player.name,
            'question_id': question.id,
            'answer': data['answer'],
            'points': question.points
        })

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)