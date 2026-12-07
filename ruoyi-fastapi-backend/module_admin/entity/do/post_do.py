from sqlalchemy import CHAR, BigInteger, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from common.mixin import AuditTimeMixin
from config.database import Base
from config.env import DataBaseConfig
from utils.common_util import SqlalchemyUtil


# Base 提供 ORM 映射，AuditTimeMixin 统一声明 create_time 和 update_time。
class SysPost(AuditTimeMixin, Base):
    """岗位信息表。"""

    # 指定对应的数据库表名和建表时使用的表注释。
    __tablename__ = 'sys_post'
    __table_args__ = {'comment': '岗位信息表'}

    # Mapped[int] 描述 Python 属性类型，mapped_column() 描述数据库列及其约束。
    # post_id 是自增主键，新增岗位时可由数据库生成。
    post_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='岗位ID'
    )
    # String(n) 指定列的最大长度，nullable=False 表示数据库不允许写入 NULL。
    post_code: Mapped[str] = mapped_column(String(64), nullable=False, comment='岗位编码')
    post_name: Mapped[str] = mapped_column(String(50), nullable=False, comment='岗位名称')
    post_sort: Mapped[int] = mapped_column(Integer, nullable=False, comment='显示顺序')
    # CHAR(1) 存单字符状态值，代码中用字符串 '0' 和 '1' 判断状态。
    status: Mapped[str] = mapped_column(CHAR(1), nullable=False, comment='状态（0正常 1停用）')
    # nullable=True 允许存 NULL，server_default 声明省略该列时由数据库提供的默认值。
    create_by: Mapped[str | None] = mapped_column(String(64), nullable=True, server_default="''", comment='创建者')
    update_by: Mapped[str | None] = mapped_column(String(64), nullable=True, server_default="''", comment='更新者')
    remark: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        # PostgreSQL 显式声明 DEFAULT NULL，MySQL 省略默认值声明。
        server_default=SqlalchemyUtil.get_server_default_null(DataBaseConfig.default_source.db_type),
        comment='备注',
    )
