from typing import Literal

from pydantic import ConfigDict, Field
from pydantic_validation_decorator import NotBlank, Size

from common.mixin import DateRangeQueryMixin
from common.types import ApiUtcDateTime
from common.vo import CamelModel
from i18n.message import I18nMessage


# CamelModel 让接口可以使用 postCode 等驼峰字段名，Python 里仍写 post_code。
class PostModel(CamelModel):
    """岗位信息表对应pydantic模型。"""

    # 允许 Pydantic 从对象属性读取字段，例如从 SQLAlchemy 的 SysPost 实例创建 VO。
    model_config = ConfigDict(from_attributes=True)

    # 新增、编辑、详情和查询共用这些字段，写入时的必填校验由 validate_fields 处理。
    post_id: int | None = Field(default=None, description='岗位ID')
    post_code: str | None = Field(default=None, description='岗位编码')
    post_name: str | None = Field(default=None, description='岗位名称')
    post_sort: int | None = Field(default=None, description='显示顺序')
    status: Literal['0', '1'] | None = Field(default=None, description='状态（0正常 1停用）')
    create_by: str | None = Field(default=None, description='创建者')
    create_time: ApiUtcDateTime | None = Field(default=None, description='创建时间')
    update_by: str | None = Field(default=None, description='更新者')
    update_time: ApiUtcDateTime | None = Field(default=None, description='更新时间')
    remark: str | None = Field(default=None, description='备注')

    # 校验装饰器在取值时检查是否为空及长度，错误消息可按请求语言翻译。
    @NotBlank(field_name='post_code', message=I18nMessage('岗位编码不能为空', msg_key='validation.postCodeRequired'))
    @Size(
        field_name='post_code',
        min_length=0,
        max_length=64,
        message=I18nMessage('岗位编码长度不能超过64个字符', msg_key='validation.postCodeLength'),
    )
    def get_post_code(self) -> str | None:
        """
        校验并返回岗位编码。

        :return: 岗位编码
        """
        return self.post_code

    @NotBlank(field_name='post_name', message=I18nMessage('岗位名称不能为空', msg_key='validation.postNameRequired'))
    @Size(
        field_name='post_name',
        min_length=0,
        max_length=50,
        message=I18nMessage('岗位名称长度不能超过50个字符', msg_key='validation.postNameLength'),
    )
    def get_post_name(self) -> str | None:
        """
        校验并返回岗位名称。

        :return: 岗位名称
        """
        return self.post_name

    @NotBlank(field_name='post_sort', message=I18nMessage('显示顺序不能为空', msg_key='validation.orderRequired'))
    def get_post_sort(self) -> int | None:
        """
        校验并返回显示顺序。

        :return: 显示顺序
        """
        return self.post_sort

    # Controller 的 @ValidateFields 会调用这个方法，集中执行新增和编辑的字段校验。
    def validate_fields(self) -> None:
        """校验岗位编码、岗位名称、显示顺序。"""
        self.get_post_code()
        self.get_post_name()
        self.get_post_sort()


class PostQueryModel(DateRangeQueryMixin, PostModel):
    """岗位管理不分页查询模型。"""

    # 复用岗位字段作为查询条件，日期字段由 DateRangeQueryMixin 校验和规范化。
    begin_time: str | None = Field(default=None, description='开始时间')
    end_time: str | None = Field(default=None, description='结束时间')


class PostPageQueryModel(PostQueryModel):
    """岗位管理分页查询模型。"""

    # 在查询条件上补充分页参数，默认取第 1 页，每页 10 条。
    page_num: int = Field(default=1, description='当前页码')
    page_size: int = Field(default=10, description='每页记录数')


class DeletePostModel(CamelModel):
    """删除岗位模型。"""

    # 保留 Controller 传入的路径字符串，批量删除时由 Service 按逗号拆分 ID。
    post_ids: str = Field(description='需要删除的岗位ID')
