from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20))  # 题型: single/multi/truefalse/fill/short
    content = db.Column(db.Text, nullable=False)
    options = db.Column(db.Text)  # JSON格式存储选项
    answer = db.Column(db.Text, nullable=False)
    points = db.Column(db.Integer, default=10)
    is_active = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'type': self.type,
            'content': self.content,
            'options': self.options,
            'answer': self.answer,
            'points': self.points,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
class Player(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(100))  # 新增部门字段
    score = db.Column(db.Integer, default=0)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'score': self.score
        }    
    
    def init_db():
    db.create_all()
    # 只在表为空时初始化测试选手
    if not Player.query.first():
        players = [
            Player(name='选手1', department='技术部'),
            Player(name='选手2', department='销售部'),
            Player(name='选手3', department='市场部')
        ]
        db.session.add_all(players)
        db.session.commit()


    #添加获取未评分简答题的方法
    def get_unscored_answers(self):
        return AnswerRecord.query.join(Question).filter(
            AnswerRecord.player_id == self.id,
            AnswerRecord.scored == False,
            Question.type == 'short'
        ).all()

class AnswerRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(db.Integer, db.ForeignKey('player.id'))
    question_id = db.Column(db.Integer, db.ForeignKey('question.id'))
    answer = db.Column(db.Text)
    is_correct = db.Column(db.Boolean)
    scored = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    player = db.relationship('Player', backref='answers')
    question = db.relationship('Question', backref='answers')

class Contest(db.Model):  # 新增比赛模型
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=False)


def init_db():
    db.create_all()
    # 初始化测试选手
    if not Player.query.first():
        players = [
            Player(name='选手1'),
            Player(name='选手2'),
            Player(name='选手3')
        ]
        db.session.add_all(players)
        db.session.commit()