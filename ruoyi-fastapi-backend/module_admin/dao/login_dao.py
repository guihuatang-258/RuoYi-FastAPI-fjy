from sqlalchemy import Nullable, Row, Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from module_admin.entity.do.dept_do import SysDept
from module_admin.entity.do.user_do import SysUser


async def login_by_account(db: AsyncSession, user_name: str) -> Row[SysUser, SysDept | None] | None:
    """
    根据用户名查询用户信息。

    :param db: orm对象
    :param user_name: 用户名
    :return: 用户及其有效部门，未匹配用户时返回 None
    """
    statement: Select[SysUser, SysDept | None] = (
        # 每行选出用户和部门两个 ORM 对象，Nullable() 向类型检查器说明部门可能是 None。
        select(SysUser, Nullable(SysDept))
        # 按用户名精确查找，只保留未被逻辑删除的用户。
        .where(SysUser.user_name == user_name, SysUser.del_flag == '0')
        # LEFT JOIN 只匹配启用且未删除的部门，匹配不到时仍保留用户这一行。
        .join(
            SysDept,
            and_(SysUser.dept_id == SysDept.dept_id, SysDept.status == '0', SysDept.del_flag == '0'),
            isouter=True,
        )
        .distinct()
    )
    # execute() 才会发出 SQL。first() 返回包含用户和部门的第一行，找不到用户时返回 None。
    return (await db.execute(statement)).first()
