# 三维与低饱和图像方向

用户偏好：丰富、漂亮、优先有意义的3D，不以固定小数量限制图组。先做figure-plan，图像有足够信息和版面支持时主动补几何剖切、局部放大、时间切片、等值面、响应面与投影。完整图库和正文精选分开，服务于论文阅读。

采用矿物蓝、灰绿、黏土红、暖沙和紫灰等低饱和类别色；深灰文字、浅背景和克制网格。templates/figures/palettes.json是本项目实际色值，不声称属于某个有认证的“莫兰迪标准”。类别区分、连续数值与正负偏差采用不同色图，不将所有图简单去饱和。

连续数值场优先有序亮度；如需可校准的感知均匀性，可选择官方验证过的色表并检查版本，而非声称本项目自选颜色已被验证。低饱和不意味着低对比，灰度、色觉和最终尺寸都要看。

3D机理/几何可以使用柔和主光、填充光、接触阴影、哑光材质和正交/长焦视角；最终论文避免景深、强辉光与镜面高光遮挡。定量场优先不受灯光改色的映射或另附未调色数据视图；色标对应原始数值而非渲染亮度。

PyVista原技能中的jet示例不沿用，eye-dome lighting不当作LOD。Three.js更适合交互检查，静态论文仍要输出可重现PNG。Blender用于形体而非伪造数值结果；没有Blender或PyVista时可用已验证的Matplotlib3D路线，明确说明实际后端。

参考：
- https://matplotlib.org/stable/gallery/mplot3d/index.html
- https://matplotlib.org/stable/users/explain/colors/colormaps.html
- https://seaborn.pydata.org/tutorial/color_palettes.html
- https://docs.pyvista.org/
- https://plotly.com/python/static-image-export/
